"""Shot feedback validation and the feedback.jsonl log."""

from __future__ import annotations

import json
import threading
from datetime import datetime
from typing import Any

from foreai.config import ROOT
from foreai.shots import ShotDataError


FEEDBACK_REASONS = {
    "fault_wrong": "The fault is wrong",
    "cause_unclear": "The cause doesn't fit my swing",
    "fix_unclear": "The fix is unclear or hard to do",
    "other": "Something else",
}

MAX_FEEDBACK_NOTE = 500

FEEDBACK_LOG = ROOT / "feedback.jsonl"

_feedback_file_lock = threading.Lock()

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
