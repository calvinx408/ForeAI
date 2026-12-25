"""Local web interface: JSON API and the built React page."""

from __future__ import annotations

import json
import math
import re
import urllib.error
from datetime import datetime
from pathlib import Path
from http.server import BaseHTTPRequestHandler
from urllib.parse import unquote
from typing import Any

from foreai.config import (
    ASSET_CONTENT_TYPES,
    CLUB_CODES,
    DEFAULT_MODEL,
    MAX_QUESTION,
    MAX_REQUEST_BYTES,
    WEB_ROOT,
)
from foreai import history, strike
from foreai.feedback import append_feedback_log, validate_feedback
from foreai.ollama import _ollama_json, answer_followup
from foreai.shots import ShotDataError, normalize_shot


def _parse_impact(value: Any) -> dict[str, float] | None:
    """Optional impact location, in millimetres from the sweet spot. Positive vertical is high, positive horizontal is toward the toe."""
    if value is None:
        return None
    ok = (
        isinstance(value, dict)
        and all(
            isinstance(value.get(key), (int, float))
            and not isinstance(value.get(key), bool)
            and math.isfinite(value[key])
            for key in ("vertical_mm", "horizontal_mm")
        )
    )
    if not ok:
        raise ShotDataError("Impact needs numeric vertical_mm and horizontal_mm values.")
    return {"vertical_mm": float(value["vertical_mm"]), "horizontal_mm": float(value["horizontal_mm"])}
from foreai.state import AppState
from foreai.uneekor import ShotFolderWatcher


SHOT_FEEDBACK_PATH = re.compile(r"/api/shots/([0-9a-f-]{36})/feedback")

SHOT_ASK_PATH = re.compile(r"/api/shots/([0-9a-f-]{36})/ask")
HISTORY_COACH_PATH = re.compile(r"/api/history/(\d+)/coach")
SESSION_SHOTS_PATH = re.compile(r"/api/sessions/([^/]+)/shots")
STRIKE_PATH = re.compile(r"/api/strikes/([0-9]{1,9})")
STRIKE_FRAME_PATH = re.compile(r"/api/strikes/([0-9]{1,9})/frames/([0-9]{1,2})")
STRIKE_PHOTO_PATH = re.compile(r"/api/strikes/([0-9]{1,9})/photo")

class ForeAIRequestHandler(BaseHTTPRequestHandler):
    state: AppState
    watcher: ShotFolderWatcher | None = None
    shot_dir: Path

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
                club = self.state.selected_club
            watcher = self.watcher
            self._send_json(
                200,
                {
                    "ollama": ollama,
                    "ai_enabled": self.state.ai_enabled,
                    "uneekor": {
                        "folder": str(watcher.folder) if watcher else "",
                        "found": bool(watcher and watcher.folder.is_dir()),
                        "shots_found": watcher.shots_found if watcher else 0,
                        "last_shot": watcher.last_shot if watcher else "",
                        "club": club,
                    },
                },
            )
            return
        if self.path == "/api/shots":
            self._send_json(200, {"shots": self.state.snapshot()})
            return
        if self.path == "/api/sessions":
            self._send_json(200, {"sessions": history.sessions(self.shot_dir)})
            return
        session_match = SESSION_SHOTS_PATH.fullmatch(self.path)
        if session_match:
            session_id = unquote(session_match.group(1))
            self._send_json(200, {"shots": history.session_shots(self.shot_dir, session_id)})
            return
        strike_match = STRIKE_PATH.fullmatch(self.path)
        if strike_match:
            self._send_json(200, strike.read_strike(self.shot_dir, strike_match.group(1)))
            return
        photo_match = STRIKE_PHOTO_PATH.fullmatch(self.path)
        if photo_match:
            self._send_strike_photo(photo_match.group(1), strike.PHOTO_FILE)
            return
        frame_match = STRIKE_FRAME_PATH.fullmatch(self.path)
        if frame_match:
            name = strike.FRAME_PATTERN.format(int(frame_match.group(2)))
            self._send_strike_photo(frame_match.group(1), name)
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

    def _send_strike_photo(self, number: str, name: str) -> None:
        try:
            contents = (self.shot_dir / number / name).read_bytes()
        except OSError:
            self._send_json(404, {"error": "No impact photo for that shot."})
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Content-Length", str(len(contents)))
        self.send_header("Cache-Control", "private, max-age=600")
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
        if context["status"] == "off":
            self._send_json(409, {"error": "Coaching was off for this shot, so it can't answer questions."})
            return
        if context["status"] not in ("complete", "error"):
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

    def _handle_history_coach(self, number: str) -> None:
        summary = history.read_shot(self.shot_dir / number)
        if summary is None:
            self._send_json(404, {"error": "That saved shot couldn't be read from VIEW's folder."})
            return
        with self.state.lock:
            selected = self.state.selected_club
        club = summary["club"] if summary["club"] in CLUB_CODES else selected
        record = self.state.add_shot(
            summary["shot"],
            device=f"Uneekor VIEW (saved shot {number})",
            model=DEFAULT_MODEL,
            club=club,
            saved_shot=number,
        )
        self._send_json(202, {"id": record["id"], "status": record["status"]})

    def do_POST(self) -> None:
        coach_match = HISTORY_COACH_PATH.fullmatch(self.path)
        if coach_match:
            self._handle_history_coach(coach_match.group(1))
            return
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
                model = payload.get("model")
                ai_enabled = payload.get("ai_enabled")
                if club is None and model is None and ai_enabled is None:
                    raise ShotDataError("Send a club, a model, or ai_enabled to change.")
                if ai_enabled is not None and not isinstance(ai_enabled, bool):
                    raise ShotDataError("ai_enabled must be true or false.")
                if club is not None and (not isinstance(club, str) or club not in CLUB_CODES):
                    raise ShotDataError("Choose a supported golf club.")
                if model is not None and (
                    not isinstance(model, str) or not model.strip() or len(model) > 120
                ):
                    raise ShotDataError("Enter a valid Ollama model name.")
                with self.state.lock:
                    if club is not None:
                        self.state.selected_club = club
                    if model is not None:
                        self.state.selected_model = model.strip()
                    if ai_enabled is not None:
                        self.state.ai_enabled = ai_enabled
                    current = {
                        "club": self.state.selected_club,
                        "model": self.state.selected_model,
                        "ai_enabled": self.state.ai_enabled,
                    }
                self._send_json(200, current)
                return
            shot = normalize_shot(payload.get("shot", payload))
            impact = _parse_impact(payload.get("impact"))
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
        record = self.state.add_shot(shot, model=model, club=club, impact=impact)
        self._send_json(202, {"id": record["id"], "status": record["status"]})
