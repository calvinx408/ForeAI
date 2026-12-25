"""In-memory record of recent shots, their coaching, feedback, and follow-up questions."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime
from typing import Any

from foreai.coaching import analyze_shot
from foreai.config import DEFAULT_MODEL


class AppState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.shots: list[dict[str, Any]] = []
        self.selected_club = "Driver"
        self.selected_model = DEFAULT_MODEL
        self.ai_enabled = True

    def add_shot(
        self,
        shot: dict[str, Any],
        device: str = "Manual input",
        model: str = DEFAULT_MODEL,
        club: str = "Driver",
        estimates: dict[str, float] | None = None,
        impact: dict[str, float] | None = None,
        saved_shot: str | None = None,
    ) -> dict[str, Any]:
        record = {
            "id": str(uuid.uuid4()),
            "device": device,
            "club": club,
            "shot": shot,
            "estimates": estimates,
            "impact": impact,
            "saved_shot": saved_shot,  # VIEW's shot folder name, for the strike photo.
            "received_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "status": "analyzing" if self.ai_enabled else "off",
            "analysis": None,
            "error": None,
            "feedback": None,
            "model": model,
            "followups": [],
        }
        with self.lock:
            self.shots.insert(0, record)
            del self.shots[25:]
        if not self.ai_enabled:
            return record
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
            "estimates": shot.get("estimates"),
            "impact": shot.get("impact"),
            "saved_shot": shot.get("saved_shot"),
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
