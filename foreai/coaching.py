"""Coaching rules: good-range check, Ollama coaching request, and answer validation."""

from __future__ import annotations

import json
import re
from typing import Any

from foreai.ollama import _ollama_json, strip_thinking
from foreai.prompts import SYSTEM_PROMPT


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

# Used when a shot is already good and no model-specific marginal gain is usable.
GOOD_RANGE_TEMPO_GAIN = {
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

VIOLATION_ONE_ACTION = "fix must contain exactly one action and no alternatives"
VIOLATION_STAGNANT = "a good-range fix must change something, not maintain it"
VIOLATION_NO_GAIN = "next_gain must name one marginal improvement"
VIOLATION_GAIN_TYPE = "next_gain must match the selected fix_type"
VIOLATION_FIX_TYPE = "fix must match its selected fix_type by using the word"
GOOD_RANGE_VIOLATIONS = {VIOLATION_STAGNANT, VIOLATION_NO_GAIN, VIOLATION_GAIN_TYPE}

# Words that show a fix belongs to its fix_type.
CATEGORY_TERMS = {
    "tee height": ("tee",),
    "ball position": ("ball",),
    "dynamic loft": ("loft",),
    "club path": ("path",),
    "grip": ("grip",),
    "tempo": ("tempo", "rhythm", "pace"),
}


def _offers_alternatives(text: str) -> bool:
    text = text.lower()
    return " or " in text or "either " in text or "alternatively" in text


def _single_action(fix: str) -> str:
    """The fix without sentences that offer alternatives, at most four sentences long.

    Empty when the first sentence, which names the action, is itself a choice.
    """
    sentences = re.split(r"(?<=[.!?])\s+", fix.strip())
    if _offers_alternatives(sentences[0]):
        return ""
    return " ".join([text for text in sentences if not _offers_alternatives(text)][:4])


def _salvage(result: dict[str, Any], violations: list[str], club: str) -> dict[str, Any] | None:
    """Usable coaching from a last answer that only broke minor rules, or None."""
    serious = [text for text in violations if not text.startswith(VIOLATION_FIX_TYPE)]
    if result["good_range"]:
        if not set(serious) <= GOOD_RANGE_VIOLATIONS | {VIOLATION_ONE_ACTION}:
            return None
        # The model agrees the shot is good but won't name a usable change;
        # keep its diagnosis and give a safe marginal gain instead of failing.
        return {
            "fault": f"Already in a good range for your {club}.",
            "cause": result["cause"],
            **GOOD_RANGE_TEMPO_GAIN,
        }
    if VIOLATION_ONE_ACTION in serious:
        result = {**result, "fix": _single_action(result["fix"])}
        serious.remove(VIOLATION_ONE_ACTION)
    if serious or not result["fix"]:
        return None
    # At most the label word is missing now. Keep the advice, and relabel it if it clearly
    # names another category. "ball" is skipped because most fixes mention the ball.
    fix = result["fix"].lower()
    named = [
        kind for kind, terms in CATEGORY_TERMS.items()
        if kind != "ball position" and any(term in fix for term in terms)
    ]
    return {**result, "fix_type": named[0] if len(named) == 1 else result["fix_type"], "next_gain": ""}


def _correction_prompt(violations: list[str]) -> str:
    """Tell the model what was actually wrong, so retries can fix it."""
    parts = ["Correct your previous answer and keep the same required JSON shape."]
    if VIOLATION_ONE_ACTION in violations:
        parts.append(
            "Its fix contains more than one option or action, or is too brief "
            "for a new golfer. Replace it with one action named in plain words, "
            "followed by two or three short practical cues on the range. "
            "Do not use the words 'or', 'either', or 'alternatively'. "
            "Do not combine a clubface adjustment with a path, loft, tee, or "
            "ball-position change."
        )
    if VIOLATION_STAGNANT in violations:
        parts.append(
            "The shot is already in a good range, so do not tell the golfer to "
            "keep doing the same thing. In fix and next_gain, name one small "
            "change to try next that could gain a little more, and do not use "
            "the words 'maintain', 'keep current', 'continue current', or "
            "'no change'."
        )
    parts.append("Fix every one of these problems: " + "; ".join(violations) + ".")
    return " ".join(parts)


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
            **GOOD_RANGE_TEMPO_GAIN,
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
            messages.append({"role": "user", "content": _correction_prompt(previous_violations)})
        response = _ollama_json(
            "/api/chat",
            {
                "model": model.strip(),
                "stream": False,
                "think": False,
                "format": COACHING_SCHEMA,
                # Retries need some variation, or a deterministic model repeats itself.
                "options": {"temperature": 0 if attempt == 0 else 0.5, "num_predict": 256},
                "messages": messages,
            },
        )
        message = response.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise RuntimeError("Ollama did not return a coaching response.")
        try:
            result = json.loads(strip_thinking(content))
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
        if _offers_alternatives(fix) or fix.count(".") > 4:
            violations.append(VIOLATION_ONE_ACTION)
        category_terms = CATEGORY_TERMS[result["fix_type"]]
        if not any(term in fix for term in category_terms):
            violations.append(f"{VIOLATION_FIX_TYPE} '{category_terms[0]}'")
        if result["good_range"]:
            stagnant_phrases = ("maintain", "keep current", "continue current", "no change")
            next_gain = result["next_gain"].lower()
            if not next_gain:
                violations.append(VIOLATION_NO_GAIN)
            if any(phrase in fix or phrase in next_gain for phrase in stagnant_phrases):
                violations.append(VIOLATION_STAGNANT)
            if not any(term in next_gain for term in category_terms):
                violations.append(VIOLATION_GAIN_TYPE)
        elif "good range" in result["fault"].lower():
            violations.append("fault must not say good range when good_range is false")
        if not violations:
            if result["good_range"]:
                result["fault"] = f"Already in a good range for your {club}."
            else:
                result["next_gain"] = ""
            return result
        if attempt == 2:
            salvaged = _salvage(result, violations, club)
            if salvaged:
                return salvaged
            raise RuntimeError(
                "Ollama could not produce an actionable coaching response: "
                + "; ".join(violations)
            )
        previous_violations = violations
        previous_response = content
    raise RuntimeError("Ollama did not return a coaching response.")
