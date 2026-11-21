from __future__ import annotations

import argparse
import json
import math
import os
import re
import socket
import threading
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
WEB_ROOT = ROOT / "static"
FEEDBACK_LOG = ROOT / "feedback.jsonl"
MAX_REQUEST_BYTES = 1_000_000
MAX_OPENCONNECT_BUFFER = 1_000_000
MAX_FEEDBACK_NOTE = 500
FEEDBACK_REASONS = {
    "fault_wrong": "The fault is wrong",
    "cause_unclear": "The cause doesn't fit my swing",
    "fix_unclear": "The fix is unclear or hard to do",
    "other": "Something else",
}
SHOT_FEEDBACK_PATH = re.compile(r"/api/shots/([0-9a-f-]{36})/feedback")
SHOT_ASK_PATH = re.compile(r"/api/shots/([0-9a-f-]{36})/ask")
MAX_QUESTION = 500
MAX_HISTORY_TURNS = 6
ASSET_CONTENT_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".woff2": "font/woff2",
}
_feedback_file_lock = threading.Lock()
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3-coder:30b")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
CLUB_CODES = {
    "Driver": "DR",
    "3 Wood": "3W",
    "5 Wood": "5W",
    "3 Hybrid": "3H",
    "4 Hybrid": "4H",
    "5 Hybrid": "5H",
    "4 Iron": "4I",
    "5 Iron": "5I",
    "6 Iron": "6I",
    "7 Iron": "7I",
    "8 Iron": "8I",
    "9 Iron": "9I",
    "Pitching Wedge": "PW",
    "Gap Wedge": "GW",
    "Sand Wedge": "SW",
    "Lob Wedge": "LW",
}

COACHING_SCHEMA = {
    "type": "object",
    "properties": {
        "fault": {"type": "string"},
        "cause": {"type": "string"},
        "fix_type": {
            "type": "string",
            "enum": [
                "tee height",
                "ball position",
                "dynamic loft",
                "club path",
                "grip",
                "tempo",
            ],
        },
        "fix": {"type": "string"},
        "good_range": {"type": "boolean"},
        "next_gain": {"type": "string"},
    },
    "required": ["fault", "cause", "fix_type", "fix", "good_range", "next_gain"],
}

SYSTEM_PROMPT = """You are a practical golf swing coach for a mid-handicap golfer. Analyze only the supplied launch-monitor measurements. Assume ball and club speed are mph, carry is yards, spin is rpm, and angles are degrees unless the input says otherwise. For a driver, ball speed 140-160, launch 10-17, total spin 1800-3000, dynamic loft 12-20, angle of attack 0-5, and face-to-path within +/-2 are broadly serviceable; do not call an in-range value a fault by itself, and 2500 rpm is not high driver spin. Judge the measurements together. For other clubs, use club-appropriate ranges and do not compare iron spin to driver spin. Identify the single biggest fault limiting distance or accuracy, ranked by likely impact on score. Explain one likely swing cause in one or two short, plain-language sentences; do not offer alternative causes. Give exactly one swing change, with no alternatives, lists, or "or". Write the fix for a new golfer who has never heard of the terms: first name the one action in plain words, then give two or three short, practical cues they can try on the range (what to do with their hands, stance, ball position, or body, and what they should feel or see when it works). Use everyday comparisons where helpful. Do not state a number of degrees or inches as the instruction itself; describe the physical change instead. Choose its fix_type from tee height, ball position, dynamic loft, club path, grip, or tempo, and make the fix match that category. Avoid jargon; define any unavoidable term. When using "dynamic loft", explain it as the loft the clubface presents at impact. When using "angle of attack", explain whether the clubhead is moving up or down. Face-to-path describes the face relative to the swing path; by itself it does not reveal the face-to-target angle or the path direction. Face-to-path and spin axis mainly describe curve, not total spin. Do not blame high total spin on face-to-path, and do not recommend club path to reduce total spin; for a spin-related distance fault, consider dynamic loft, tee height, or ball position. Never invent missing measurements, strike location, or certainty beyond the data. Launch data does not directly measure ball position or strike location; describe either only as a possible cause, never as a known fact. If values are already in a good range for the stated club, set good_range true, make fault say plainly "Already in a good range for your [club].", and name one realistic marginal gain in next_gain. In that case, the fix must be a concrete action toward that same marginal gain, not advice to maintain the current setup, and fix_type must match it. Do not suggest a direct speed increase; use tempo if appropriate. Otherwise set good_range false, describe a specific fault, and next_gain must be an empty string. Mention no more than one fault. Return only the requested JSON object."""

FOLLOWUP_SYSTEM_PROMPT = """You are a practical golf swing coach answering a follow-up question about one specific shot. Use only the shot measurements, the coaching already given, and the conversation so far. Explain in plain language that a new golfer understands, and define any term you use. Do not invent measurements, strike location, or certainty. Launch data cannot show exactly what the golfer did, so when asked what they were trying to do, give the most likely explanation and say that it is a likely guess. When asked whether a fix will work, explain which numbers it should change and what the golfer should feel or watch for, and say that it cannot be guaranteed from one shot. Keep answers under 150 words. Return plain text, not JSON."""

FIELD_ALIASES = {
    "ball_speed": {"ballspeed", "ball_speed"},
    "launch_angle": {"launchangle", "vla", "vertical_launch_angle"},
    "spin_rate": {"spinrate", "totalspin", "total_spin"},
    "spin_axis": {"spinaxis", "spin_axis"},
    "dynamic_loft": {"dynamicloft", "dynamic_loft", "loft"},
    "angle_of_attack": {"angleofattack", "angle_of_attack", "aoa"},
    "face_to_path": {"facetopath", "face_to_path"},
    "club_speed": {"clubspeed", "club_speed"},
    "carry_distance": {"carrydistance", "carry_distance", "carry"},
}

GS_PRO_FIELDS = {
    "ball_speed": ("ball", ("Speed",)),
    "launch_angle": ("ball", ("VLA", "LaunchAngle")),
    "spin_rate": ("ball", ("TotalSpin", "SpinRate")),
    "spin_axis": ("ball", ("SpinAxis",)),
    "dynamic_loft": ("club", ("Loft", "DynamicLoft")),
    "angle_of_attack": ("club", ("AngleOfAttack",)),
    "club_speed": ("club", ("Speed",)),
    "carry_distance": ("ball", ("CarryDistance",)),
}


class ShotDataError(ValueError):
    pass


class AppState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.shots: list[dict[str, Any]] = []
        self.openconnect_clients = 0
        self.last_device = ""
        self.selected_club = "Driver"

    def add_shot(
        self,
        shot: dict[str, Any],
        device: str = "Manual input",
        model: str = DEFAULT_MODEL,
        club: str = "Driver",
    ) -> dict[str, Any]:
        record = {
            "id": str(uuid.uuid4()),
            "device": device,
            "club": club,
            "shot": shot,
            "received_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "status": "analyzing",
            "analysis": None,
            "error": None,
            "feedback": None,
            "model": model,
            "followups": [],
        }
        with self.lock:
            self.shots.insert(0, record)
            del self.shots[25:]
        threading.Thread(
            target=self._analyze, args=(record, model, club), daemon=True
        ).start()
        return record

    def _analyze(self, record: dict[str, Any], model: str, club: str) -> None:
        try:
            result = analyze_shot(record["shot"], model, club)
        except Exception as exc:
            with self.lock:
                record["status"] = "error"
                record["error"] = str(exc)
            return
        with self.lock:
            record["status"] = "complete"
            record["analysis"] = result

    @staticmethod
    def _public(shot: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": shot["id"],
            "device": shot["device"],
            "club": shot["club"],
            "shot": shot["shot"],
            "received_at": shot["received_at"],
            "status": shot["status"],
            "analysis": shot["analysis"],
            "error": shot["error"],
            "feedback": shot["feedback"],
            "followups": list(shot["followups"]),
        }

    def snapshot(self) -> list[dict[str, Any]]:
        with self.lock:
            return [self._public(shot) for shot in self.shots]

    def followup_context(self, shot_id: str) -> dict[str, Any] | None:
        with self.lock:
            for shot in self.shots:
                if shot["id"] == shot_id:
                    return {
                        "shot": dict(shot["shot"]),
                        "club": shot["club"],
                        "status": shot["status"],
                        "analysis": shot["analysis"],
                        "model": shot["model"],
                        "followups": list(shot["followups"]),
                    }
        return None

    def add_followup(self, shot_id: str, turn: dict[str, Any]) -> dict[str, Any] | None:
        with self.lock:
            for shot in self.shots:
                if shot["id"] == shot_id:
                    shot["followups"].append(turn)
                    return self._public(shot)
        return None

    def set_feedback(
        self, shot_id: str, feedback: dict[str, Any]
    ) -> dict[str, Any] | None:
        with self.lock:
            for shot in self.shots:
                if shot["id"] == shot_id:
                    shot["feedback"] = feedback
                    return self._public(shot)
        return None


def _key(value: str) -> str:
    return "".join(char.lower() for char in value if char.isalnum())


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _find_value(source: dict[str, Any], aliases: set[str]) -> float | None:
    for key, value in source.items():
        if _key(str(key)) in aliases:
            number = _number(value)
            if number is not None:
                return number
    return None


def normalize_shot(payload: Any) -> dict[str, float | None]:
    if not isinstance(payload, dict):
        raise ShotDataError("Shot data must be a JSON object.")

    ball = payload.get("BallData", payload.get("ballData", {}))
    club = payload.get("ClubData", payload.get("clubData", {}))
    if not isinstance(ball, dict) or not isinstance(club, dict):
        raise ShotDataError("BallData and ClubData must be JSON objects.")

    normalized: dict[str, float | None] = {}
    for field, aliases in FIELD_ALIASES.items():
        if field == "face_to_path":
            normalized[field] = _find_value(payload, aliases)
            if normalized[field] is None:
                normalized[field] = _find_value(club, aliases)
            continue
        value = _find_value(payload, aliases)
        group, gspro_keys = GS_PRO_FIELDS[field]
        nested = ball if group == "ball" else club
        if value is None:
            value = _find_value(nested, {_key(item) for item in gspro_keys} | aliases)
        normalized[field] = value

    if normalized["spin_rate"] is None:
        back_spin = _find_value(ball, {"backspin"})
        side_spin = _find_value(ball, {"sidespin"})
        if back_spin is not None and side_spin is not None:
            normalized["spin_rate"] = math.hypot(back_spin, side_spin)

    if normalized["face_to_path"] is None:
        face_to_target = _find_value(club, {"facetotarget"})
        club_path = _find_value(club, {"path"})
        if face_to_target is not None and club_path is not None:
            normalized["face_to_path"] = face_to_target - club_path

    if normalized["ball_speed"] is None and normalized["carry_distance"] is None:
        raise ShotDataError("Include at least ball_speed or carry_distance.")
    if sum(value is not None for value in normalized.values()) < 2:
        raise ShotDataError("Include at least two measured shot fields.")
    return normalized


def is_heartbeat(payload: dict[str, Any]) -> bool:
    options = payload.get("ShotDataOptions", {})
    return (
        isinstance(options, dict) and options.get("IsHeartBeat") is True
    ) or str(payload.get("Type", "")).lower() == "heartbeat"


def is_ready_only(payload: dict[str, Any]) -> bool:
    options = payload.get("ShotDataOptions", {})
    ball = payload.get("BallData", {})
    contains_ball = isinstance(options, dict) and options.get("ContainsBallData") is True
    speed = ball.get("Speed") if isinstance(ball, dict) else None
    return not contains_ball and _number(speed) is None and not is_heartbeat(payload)


def extract_json_objects(buffer: bytes) -> tuple[list[bytes], bytes]:
    objects: list[bytes] = []
    start: int | None = None
    depth = 0
    in_string = False
    escape = False

    for index, byte in enumerate(buffer):
        if in_string:
            if escape:
                escape = False
            elif byte == 0x5C:
                escape = True
            elif byte == 0x22:
                in_string = False
            continue
        if byte == 0x22:
            in_string = True
        elif byte == 0x7B:
            if depth == 0:
                start = index
            depth += 1
        elif byte == 0x7D and depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                objects.append(buffer[start : index + 1])
                start = None

    remainder = buffer[start:] if start is not None else b""
    return objects, remainder


def _response(code: int, message: str, **extra: Any) -> bytes:
    body = {"Code": code, "Message": message, **extra}
    return (json.dumps(body, separators=(",", ":")) + "\n").encode("utf-8")


def _ollama_json(path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    url = f"{OLLAMA_URL.rstrip('/')}{path}"
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8") if body is not None else None,
        headers={"Content-Type": "application/json"} if body is not None else {},
        method="POST" if body is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"Ollama returned HTTP {exc.code}: {detail or exc.reason}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            "Could not reach Ollama at "
            f"{OLLAMA_URL}. Start Ollama and make sure a model is installed."
        ) from exc
    except (TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Ollama returned an invalid response: {exc}") from exc
    if not isinstance(result, dict):
        raise RuntimeError("Ollama returned an unexpected response.")
    return result


def _driver_is_in_good_range(shot: dict[str, float | None]) -> bool:
    ball_speed = shot.get("ball_speed")
    club_speed = shot.get("club_speed")
    launch = shot.get("launch_angle")
    spin = shot.get("spin_rate")
    loft = shot.get("dynamic_loft")
    attack = shot.get("angle_of_attack")
    face_to_path = shot.get("face_to_path")
    spin_axis = shot.get("spin_axis")
    if (
        ball_speed is None
        or club_speed is None
        or launch is None
        or spin is None
        or loft is None
        or attack is None
        or face_to_path is None
        or spin_axis is None
    ):
        return False
    smash_factor = ball_speed / club_speed if club_speed else 0
    return (
        1.42 <= smash_factor <= 1.53
        and 10 <= launch <= 17
        and 1800 <= spin <= 3000
        and 12 <= loft <= 20
        and 0 <= attack <= 5
        and abs(face_to_path) <= 2
        and abs(spin_axis) <= 6
    )


def analyze_shot(
    shot: dict[str, float | None], model: str, club: str
) -> dict[str, Any]:
    if club == "Driver" and _driver_is_in_good_range(shot):
        return {
            "fault": "Already in a good range for your Driver.",
            "cause": (
                "Your ball speed, launch, spin, and direction numbers are all "
                "in broadly useful driver ranges, so no major limiter stands out."
            ),
            "fix_type": "tempo",
            "fix": (
                "Make your transition from the top of the swing a little "
                "smoother and quicker. Start the downswing by moving your hips "
                "toward the target while your arms stay relaxed. Try swinging "
                "to a balanced finish where you can hold your pose for three "
                "seconds."
            ),
            "good_range": True,
            "next_gain": (
                "A small tempo improvement may add club speed without disturbing "
                "your current launch and direction."
            ),
        }
    return analyze_with_ollama(shot, model, club)


def analyze_with_ollama(
    shot: dict[str, float | None], model: str, club: str = "Driver"
) -> dict[str, Any]:
    if not isinstance(model, str) or not model.strip() or len(model) > 120:
        raise ValueError("Enter a valid Ollama model name.")
    base_messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": json.dumps({"club": club, **shot}, separators=(",", ":")),
        },
    ]
    previous_violations: list[str] = []
    previous_response = ""
    for attempt in range(3):
        messages = base_messages.copy()
        if previous_violations:
            messages.append(
                {"role": "assistant", "content": previous_response}
            )
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "Correct your previous answer. Its fix contains more than "
                        "one option or action, or is too brief for a new golfer. "
                        "Replace it with one action named in plain words, followed "
                        "by two or three short practical cues on the range. "
                        "Do not use the words 'or', 'either', or 'alternatively'. "
                        "Do not combine a clubface adjustment with a path, loft, "
                        "tee, or ball-position change. Keep the same required JSON "
                        "shape. Also address: "
                        + "; ".join(previous_violations)
                        + "."
                    ),
                }
            )
        response = _ollama_json(
            "/api/chat",
            {
                "model": model.strip(),
                "stream": False,
                "format": COACHING_SCHEMA,
                "options": {"temperature": 0, "num_predict": 256},
                "messages": messages,
            },
        )
        message = response.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise RuntimeError("Ollama did not return a coaching response.")
        try:
            result = json.loads(content)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Ollama returned malformed coaching JSON.") from exc
        if not isinstance(result, dict) or any(
            key not in result for key in COACHING_SCHEMA["required"]
        ):
            raise RuntimeError("Ollama returned an incomplete coaching response.")
        if (
            result["fix_type"]
            not in COACHING_SCHEMA["properties"]["fix_type"]["enum"]
        ):
            raise RuntimeError("Ollama returned an unsupported type of swing fix.")
        if not all(
            isinstance(result[key], str)
            for key in ("fault", "cause", "fix", "next_gain")
        ) or not isinstance(result["good_range"], bool):
            raise RuntimeError("Ollama returned a coaching response in the wrong format.")

        violations = []
        if not result["fault"].strip() or not result["cause"].strip() or not result["fix"].strip():
            violations.append("fault, cause, and fix must not be empty")
        fix = result["fix"].lower()
        if (
            " or " in fix
            or "either " in fix
            or "alternatively" in fix
            or fix.count(".") > 4
        ):
            violations.append("fix must contain exactly one action and no alternatives")
        category_terms = {
            "tee height": ("tee",),
            "ball position": ("ball",),
            "dynamic loft": ("loft",),
            "club path": ("path",),
            "grip": ("grip",),
            "tempo": ("tempo",),
        }[result["fix_type"]]
        if not any(term in fix for term in category_terms):
            violations.append("fix must match its selected fix_type")
        if result["good_range"]:
            stagnant_phrases = ("maintain", "keep current", "continue current", "no change")
            next_gain = result["next_gain"].lower()
            if not next_gain:
                violations.append("next_gain must name one marginal improvement")
            if any(phrase in fix or phrase in next_gain for phrase in stagnant_phrases):
                violations.append("a good-range fix must change something, not maintain it")
            if not any(term in next_gain for term in category_terms):
                violations.append("next_gain must match the selected fix_type")
        elif "good range" in result["fault"].lower():
            violations.append("fault must not say good range when good_range is false")
        if not violations:
            if result["good_range"]:
                result["fault"] = f"Already in a good range for your {club}."
            else:
                result["next_gain"] = ""
            return result
        if attempt == 2:
            raise RuntimeError(
                "Ollama could not produce an actionable coaching response: "
                + "; ".join(violations)
            )
        previous_violations = violations
        previous_response = content
    raise RuntimeError("Ollama did not return a coaching response.")


class OpenConnectServer(threading.Thread):
    def __init__(self, state: AppState, host: str, port: int) -> None:
        super().__init__(name="openconnect-server", daemon=True)
        self.state = state
        self.host = host
        self.port = port
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind((host, port))
        self.port = self.listener.getsockname()[1]
        self.listener.listen()
        self.listener.settimeout(1)
        self.stopping = threading.Event()

    def run(self) -> None:
        while not self.stopping.is_set():
            try:
                connection, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                if self.stopping.is_set():
                    break
                raise
            threading.Thread(
                target=self._handle_client, args=(connection,), daemon=True
            ).start()

    def stop(self) -> None:
        self.stopping.set()
        self.listener.close()

    def _handle_client(self, connection: socket.socket) -> None:
        with connection:
            connection.settimeout(30)
            with self.state.lock:
                self.state.openconnect_clients += 1
            buffer = b""
            try:
                while True:
                    try:
                        chunk = connection.recv(65536)
                    except socket.timeout:
                        continue
                    if not chunk:
                        break
                    buffer += chunk
                    if len(buffer) > MAX_OPENCONNECT_BUFFER:
                        connection.sendall(_response(501, "OpenConnect message too large"))
                        break
                    messages, buffer = extract_json_objects(buffer)
                    for message in messages:
                        self._handle_message(connection, message)
            except (ConnectionError, OSError):
                pass
            finally:
                with self.state.lock:
                    self.state.openconnect_clients -= 1

    def _handle_message(self, connection: socket.socket, message: bytes) -> None:
        try:
            payload = json.loads(message.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            connection.sendall(_response(501, "Invalid JSON"))
            return
        if not isinstance(payload, dict):
            connection.sendall(_response(501, "Expected a JSON object"))
            return
        if is_heartbeat(payload):
            connection.sendall(_response(200, "HeartBeat"))
            return
        if is_ready_only(payload):
            with self.state.lock:
                club_code = CLUB_CODES[self.state.selected_club]
            connection.sendall(
                _response(
                    201,
                    "GSPro Player Information",
                    Player={"Handed": "RH", "Club": club_code},
                )
            )
            return
        try:
            shot = normalize_shot(payload)
        except ShotDataError as exc:
            connection.sendall(_response(501, str(exc)))
            return
        device = payload.get("DeviceID", "OpenConnect monitor")
        device_name = device if isinstance(device, str) and device else "OpenConnect monitor"
        with self.state.lock:
            self.state.last_device = device_name
            club = self.state.selected_club
        self.state.add_shot(shot, device_name, club=club)
        connection.sendall(_response(200, "Shot received successfully"))


def validate_feedback(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ShotDataError("Feedback must be a JSON object.")
    helpful = payload.get("helpful")
    if not isinstance(helpful, bool):
        raise ShotDataError("Say whether the coaching was helpful.")
    reasons = payload.get("reasons", [])
    if not isinstance(reasons, list) or any(
        not isinstance(reason, str) or reason not in FEEDBACK_REASONS
        for reason in reasons
    ):
        raise ShotDataError("Choose supported feedback reasons.")
    note = payload.get("note", "")
    if not isinstance(note, str) or len(note) > MAX_FEEDBACK_NOTE:
        raise ShotDataError(
            f"Note must be text up to {MAX_FEEDBACK_NOTE} characters."
        )
    return {
        "helpful": helpful,
        "reasons": list(dict.fromkeys(reasons)),
        "note": note.strip(),
        "submitted_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def answer_followup(context: dict[str, Any], question: str) -> str:
    history = context["followups"][-MAX_HISTORY_TURNS:]
    shot_text = json.dumps({"club": context["club"], **context["shot"]}, separators=(",", ":"))
    coaching_text = json.dumps(context["analysis"], separators=(",", ":"))
    messages: list[dict[str, str]] = [
        {"role": "system", "content": FOLLOWUP_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"Shot data: {shot_text}\nCoaching already given: {coaching_text}",
        },
        {"role": "assistant", "content": "Understood. What would you like to know about this shot?"},
    ]
    for turn in history:
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({"role": "assistant", "content": turn["answer"]})
    messages.append({"role": "user", "content": question})

    response = _ollama_json(
        "/api/chat",
        {
            "model": context["model"],
            "stream": False,
            "options": {"temperature": 0.2, "num_predict": 400},
            "messages": messages,
        },
    )
    message = response.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise RuntimeError("Ollama did not return an answer.")
    text = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
    if not text:
        raise RuntimeError("Ollama returned an empty answer.")
    return text


def append_feedback_log(shot: dict[str, Any]) -> None:
    entry = {
        "shot_id": shot["id"],
        "received_at": shot["received_at"],
        "device": shot["device"],
        "club": shot["club"],
        "shot": shot["shot"],
        "analysis": shot["analysis"],
        "feedback": shot["feedback"],
    }
    with _feedback_file_lock:
        with FEEDBACK_LOG.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")


class ForeAIRequestHandler(BaseHTTPRequestHandler):
    state: AppState
    openconnect_host: str
    openconnect_port: int

    def log_message(self, format: str, *args: Any) -> None:
        print(f"[http] {self.address_string()} - {format % args}")

    def _send_json(self, status: int, body: dict[str, Any]) -> None:
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:
        if self.path == "/api/status":
            try:
                models_response = _ollama_json("/api/tags")
                models = [
                    item["name"]
                    for item in models_response.get("models", [])
                    if isinstance(item, dict) and isinstance(item.get("name"), str)
                ]
                ollama = {"connected": True, "models": models}
            except (RuntimeError, urllib.error.URLError) as exc:
                ollama = {"connected": False, "models": [], "error": str(exc)}
            with self.state.lock:
                clients = self.state.openconnect_clients
                last_device = self.state.last_device
                club = self.state.selected_club
            self._send_json(
                200,
                {
                    "ollama": ollama,
                    "openconnect": {
                        "host": self.openconnect_host,
                        "port": self.openconnect_port,
                        "lan_ip": local_ipv4(),
                        "clients": clients,
                        "last_device": last_device,
                        "club": club,
                    },
                },
            )
            return
        if self.path == "/api/shots":
            self._send_json(200, {"shots": self.state.snapshot()})
            return
        if self.path.startswith("/assets/"):
            self._send_asset(self.path[len("/assets/"):])
            return
        if self.path not in ("/", "/index.html"):
            self._send_json(404, {"error": "Not found"})
            return
        try:
            contents = (WEB_ROOT / "index.html").read_bytes()
        except OSError as exc:
            self._send_json(500, {"error": f"Could not load the app interface: {exc}"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(contents)))
        self.end_headers()
        self.wfile.write(contents)

    def _send_asset(self, relative: str) -> None:
        assets_root = (WEB_ROOT / "assets").resolve()
        target = (assets_root / relative).resolve()
        content_type = ASSET_CONTENT_TYPES.get(target.suffix)
        if content_type is None or not target.is_relative_to(assets_root) or not target.is_file():
            self._send_json(404, {"error": "Not found"})
            return
        contents = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(contents)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(contents)

    def _handle_feedback(self, shot_id: str) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length."})
            return
        if length <= 0 or length > MAX_REQUEST_BYTES:
            self._send_json(413, {"error": "Request must be between 1 byte and 1 MB."})
            return
        try:
            feedback = validate_feedback(
                json.loads(self.rfile.read(length).decode("utf-8"))
            )
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Request body must contain valid JSON."})
            return
        except ShotDataError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        shot = self.state.set_feedback(shot_id, feedback)
        if shot is None:
            self._send_json(404, {"error": "That shot is no longer in the recent list."})
            return
        append_feedback_log(shot)
        self._send_json(200, {"id": shot_id, "feedback": feedback})

    def _handle_followup(self, shot_id: str) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length."})
            return
        if length <= 0 or length > MAX_REQUEST_BYTES:
            self._send_json(413, {"error": "Request must be between 1 byte and 1 MB."})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Request body must contain valid JSON."})
            return
        question = payload.get("question") if isinstance(payload, dict) else None
        if not isinstance(question, str) or not question.strip():
            self._send_json(400, {"error": "Type a question first."})
            return
        question = question.strip()
        if len(question) > MAX_QUESTION:
            self._send_json(400, {"error": f"Keep questions under {MAX_QUESTION} characters."})
            return
        context = self.state.followup_context(shot_id)
        if context is None:
            self._send_json(404, {"error": "That shot is no longer in the recent list."})
            return
        if context["status"] != "complete" or not context["analysis"]:
            self._send_json(409, {"error": "Wait for the coaching on this shot to finish first."})
            return
        try:
            answer = answer_followup(context, question)
        except RuntimeError as exc:
            self._send_json(502, {"error": str(exc)})
            return
        turn = {
            "question": question,
            "answer": answer,
            "asked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        if self.state.add_followup(shot_id, turn) is None:
            self._send_json(404, {"error": "That shot is no longer in the recent list."})
            return
        self._send_json(200, {"id": shot_id, "turn": turn})

    def do_POST(self) -> None:
        feedback_match = SHOT_FEEDBACK_PATH.fullmatch(self.path)
        if feedback_match:
            self._handle_feedback(feedback_match.group(1))
            return
        ask_match = SHOT_ASK_PATH.fullmatch(self.path)
        if ask_match:
            self._handle_followup(ask_match.group(1))
            return
        if self.path not in ("/api/analyze", "/api/settings"):
            self._send_json(404, {"error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length."})
            return
        if length <= 0 or length > MAX_REQUEST_BYTES:
            self._send_json(413, {"error": "Request must be between 1 byte and 1 MB."})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ShotDataError("Request body must be a JSON object.")
            if self.path == "/api/settings":
                club = payload.get("club")
                if not isinstance(club, str) or club not in CLUB_CODES:
                    raise ShotDataError("Choose a supported golf club.")
                with self.state.lock:
                    self.state.selected_club = club
                self._send_json(200, {"club": club})
                return
            shot = normalize_shot(payload.get("shot", payload))
            model = payload.get("model", DEFAULT_MODEL)
            with self.state.lock:
                selected_club = self.state.selected_club
            club = payload.get("club", selected_club)
            if not isinstance(model, str) or not model.strip() or len(model) > 120:
                raise ShotDataError("Enter a valid Ollama model name.")
            if not isinstance(club, str) or club not in CLUB_CODES:
                raise ShotDataError("Choose a supported golf club.")
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Request body must contain valid JSON."})
            return
        except ShotDataError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        record = self.state.add_shot(shot, model=model, club=club)
        self._send_json(202, {"id": record["id"], "status": record["status"]})


def local_ipv4() -> str:
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 1))
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Ollama golf swing coach")
    parser.add_argument("--http-host", default="127.0.0.1")
    parser.add_argument("--http-port", type=int, default=8765)
    parser.add_argument("--openconnect-host", default="0.0.0.0")
    parser.add_argument("--openconnect-port", type=int, default=921)
    args = parser.parse_args()

    state = AppState()
    try:
        openconnect = OpenConnectServer(
            state, args.openconnect_host, args.openconnect_port
        )
    except OSError as exc:
        raise SystemExit(
            f"Could not start the OpenConnect listener on "
            f"{args.openconnect_host}:{args.openconnect_port}: {exc}. "
            "Close other software using that port or choose another port."
        ) from exc

    handler = type(
        "ForeAIHandler",
        (ForeAIRequestHandler,),
        {
            "state": state,
            "openconnect_host": args.openconnect_host,
            "openconnect_port": args.openconnect_port,
        },
    )
    try:
        http_server = ThreadingHTTPServer((args.http_host, args.http_port), handler)
    except OSError as exc:
        openconnect.stop()
        raise SystemExit(f"Could not start the local web app: {exc}") from exc

    openconnect.start()
    print(f"ForeAI coach: http://{args.http_host}:{args.http_port}")
    print(
        "OpenConnect v1: "
        f"{local_ipv4()}:{args.openconnect_port} "
        f"(listening on {args.openconnect_host})"
    )
    print(f"Ollama: {OLLAMA_URL} (default model: {DEFAULT_MODEL})")
    try:
        http_server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping ForeAI.")
    finally:
        http_server.server_close()
        openconnect.stop()


if __name__ == "__main__":
    main()
