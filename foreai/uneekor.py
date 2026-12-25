"""Reads shots that Uneekor VIEW saves to disk and turns them into ForeAI shot data.

VIEW writes one folder per shot under ShotData. Each folder's shotinfo_ai.json
holds the measured numbers, in metric units, with 99999 for "not measured".
"""

from __future__ import annotations

import json
import math
import threading
import time
from pathlib import Path
from typing import Any, Callable

from foreai.config import UNEEKOR_SHOT_DIR
from foreai.impact_estimate import estimate_impact
from foreai.state import AppState

NOT_MEASURED = 99999
MPS_TO_MPH = 2.23694
METERS_TO_YARDS = 1.09361
METERS_TO_FEET = 3.28084
DEVICE_NAME = "Uneekor VIEW"
SHOT_FILE = "shotinfo_ai.json"
GIVE_UP_AFTER_SECONDS = 30.0


def _measured(data: dict[str, Any], key: str, convert: Callable[[float], float] | None = None) -> float | None:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value == NOT_MEASURED:
        return None
    return convert(float(value)) if convert else float(value)


def parse_shot_info(info: dict[str, Any]) -> dict[str, float | None] | None:
    """Turn one shotinfo_ai.json document into ForeAI shot fields (imperial units).

    Returns None when the file has no usable "data" section.
    """
    data = info.get("data")
    if not isinstance(data, dict):
        return None

    back_spin = _measured(data, "back_spin")
    side_spin = _measured(data, "side_spin")
    # VIEW's "total" field is total distance in meters, not total spin.
    total_spin = None
    if back_spin is not None and side_spin is not None:
        total_spin = math.hypot(back_spin, side_spin)
    spin_axis = None
    if back_spin is not None and side_spin is not None and (back_spin or side_spin):
        # Angle of the spin vector: 0 is pure backspin, positive is a slice-side tilt.
        spin_axis = math.degrees(math.atan2(side_spin, back_spin))

    return {
        "ball_speed": _measured(data, "ball_speed", lambda v: v * MPS_TO_MPH),
        "launch_angle": _measured(data, "launch_angle"),
        "spin_rate": total_spin,
        "spin_axis": spin_axis,
        # The EYE MINI LITE does not measure these (see notes: 99999 / assurance 0).
        "dynamic_loft": None,
        "face_to_path": None,
        "angle_of_attack": _measured(data, "club_attack_angle"),
        "club_path": _measured(data, "club_path"),
        "club_speed": _measured(data, "club_speed", lambda v: v * MPS_TO_MPH),
        "carry_distance": _measured(data, "carry", lambda v: v * METERS_TO_YARDS),
        # Positive start direction and carry side are right of the target line.
        "start_direction": _measured(data, "side_angle"),
        "carry_side": _measured(data, "carry_side", lambda v: v * METERS_TO_YARDS),
        "total_distance": _measured(data, "total", lambda v: v * METERS_TO_YARDS),
        "apex": _measured(data, "apex", lambda v: v * METERS_TO_FEET),
        "descent_angle": _measured(data, "decent_angle"),
    }


def usable(shot: dict[str, float | None]) -> bool:
    measured = sum(value is not None for value in shot.values())
    return measured >= 2 and (shot["ball_speed"] is not None or shot["carry_distance"] is not None)


class ShotFolderWatcher(threading.Thread):
    """Watches the ShotData folder and queues each new shot for coaching.

    Shots that already exist when ForeAI starts are not imported.
    """

    def __init__(self, state: AppState, folder: Path = UNEEKOR_SHOT_DIR, poll_seconds: float = 1.0) -> None:
        super().__init__(name="uneekor-watcher", daemon=True)
        self.state = state
        self.folder = folder
        self.poll_seconds = poll_seconds
        self.stopping = threading.Event()
        self.shots_found = 0
        self.last_shot = ""

    def stop(self) -> None:
        self.stopping.set()

    def _folder_names(self) -> set[str]:
        try:
            return {entry.name for entry in self.folder.iterdir() if entry.is_dir()}
        except OSError:
            return set()

    def _read(self, name: str) -> dict[str, float | None] | None:
        path = self.folder / name / SHOT_FILE
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None  # Still being written; try again on the next poll.
        if not isinstance(info, dict):
            return None
        shot = parse_shot_info(info)
        return shot if shot and usable(shot) else None

    def run(self) -> None:
        seen = self._folder_names()
        pending: dict[str, float] = {}
        while not self.stopping.is_set():
            for name in self._folder_names() - seen:
                pending.setdefault(name, time.monotonic())
            for name in list(pending):
                shot = self._read(name)
                timed_out = time.monotonic() - pending[name] > GIVE_UP_AFTER_SECONDS
                if shot is None and not timed_out:
                    continue
                pending.pop(name)
                seen.add(name)
                if shot is None:
                    continue
                with self.state.lock:
                    club = self.state.selected_club
                    model = self.state.selected_model
                # Estimates are kept apart from measured values so coaching never sees them.
                estimates = None
                if shot.get("dynamic_loft") is None or shot.get("face_to_path") is None:
                    estimates = estimate_impact(shot, club)
                self.state.add_shot(
                    shot, device=DEVICE_NAME, model=model, club=club, estimates=estimates,
                    saved_shot=name if name.isdigit() else None,
                )
                self.shots_found += 1
                self.last_shot = name
            self.stopping.wait(self.poll_seconds)
