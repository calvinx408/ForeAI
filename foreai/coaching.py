"""Coaching for one shot, from the fixed rules in diagnosis.py."""

from __future__ import annotations

from typing import Any

from foreai.diagnosis import diagnose


def analyze_shot(shot: dict[str, float | None], club: str) -> dict[str, Any]:
    result = diagnose(shot, club)
    if result is None:
        raise RuntimeError(
            "This shot has too few measurements to judge. It needs launch or spin, plus one more, "
            "such as club speed or direction."
        )
    return result
