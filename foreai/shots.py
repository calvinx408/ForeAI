"""Turning launch-monitor JSON (GSPro OpenConnect v1 or manual field names) into shot data."""

from __future__ import annotations

import math
from typing import Any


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
