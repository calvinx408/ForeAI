"""Estimates spin loft and face-to-path from launch data, for launch monitors that don't measure them.

This is an estimate, not a measurement. It uses the standard impact-to-launch relations
for a center strike: total obliqueness from ball speed and spin, then spin loft and
face-to-path from the spin-axis tilt. Nothing here reads a sensor.

Units match VIEW's launch numbers after conversion: ball speed in mph, spin in rpm,
angles in degrees. The constant 160 comes from the standard relation between spin,
clubhead speed, and obliqueness; the unit convention behind it is not confirmed here,
so these values should be checked against a monitor that measures spin loft before
they're trusted.
"""

from __future__ import annotations

import math
from typing import Any

SPIN_CONSTANT = 160.0
DRIVER_COR = 0.83
DRIVER_CLUB_MASS_G = 200.0
IRON_COR = 0.77
IRON_CLUB_MASS_G = 256.0
BALL_MASS_G = 46.0
_MAX_ITERATIONS = 60
_TOLERANCE = 1e-10


def _club_constants(club: str) -> tuple[float, float]:
    if club == "Driver":
        return DRIVER_COR, DRIVER_CLUB_MASS_G
    return IRON_COR, IRON_CLUB_MASS_G


def _solve_spin_loft(total_obliqueness: float, ratio: float) -> float | None:
    """Solve cos(Phi) = cos(L) * cos(r * L) for L by Newton's method (radians)."""
    target = math.cos(total_obliqueness)
    loft = total_obliqueness
    for _ in range(_MAX_ITERATIONS):
        residual = math.cos(loft) * math.cos(ratio * loft) - target
        slope = -ratio * math.cos(loft) * math.sin(ratio * loft) - math.cos(ratio * loft) * math.sin(loft)
        if slope == 0:
            return None
        step = residual / slope
        loft -= step
        if not math.isfinite(loft) or not 0 < loft < math.pi / 2:
            return None
        if abs(step) < _TOLERANCE:
            return loft
    return None


def estimate_impact(shot: dict[str, Any], club: str) -> dict[str, float] | None:
    """Return estimated spin loft and face-to-path (degrees), or None when inputs are missing.

    Expects ForeAI shot fields: ball_speed (mph), spin_rate (rpm), spin_axis (degrees).
    """
    ball_speed = shot.get("ball_speed")
    spin = shot.get("spin_rate")
    spin_axis = shot.get("spin_axis")
    if ball_speed is None or spin is None or spin_axis is None:
        return None
    if ball_speed <= 0 or spin <= 0:
        return None

    cor, club_mass = _club_constants(club)
    mass_ratio = BALL_MASS_G / club_mass
    tan_obliqueness = spin * (1 + cor) / (SPIN_CONSTANT * ball_speed * (1 + mass_ratio))
    obliqueness = math.atan(tan_obliqueness)
    if obliqueness <= 0:
        return None

    axis = math.radians(spin_axis)
    if abs(math.cos(axis)) < 1e-6:
        return None  # Pure sidespin: the backspin component is zero, so the ratio is undefined.
    ratio = math.tan(axis) * (tan_obliqueness / obliqueness)

    spin_loft = _solve_spin_loft(obliqueness, ratio)
    if spin_loft is None:
        return None
    face_to_path = ratio * spin_loft
    return {
        "spin_loft": math.degrees(spin_loft),
        "face_to_path": math.degrees(face_to_path),
    }
