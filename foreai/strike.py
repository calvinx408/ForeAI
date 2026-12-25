"""Experimental: how high on the face an iron or wedge met the ball, from VIEW's impact photo.

VIEW saves a side-view photo of each impact (upside down). The lamp leaves a bright streak on
the club's toe edge. The ball's height relative to that streak, along the club, is compared
with the golfer's other shots with the same club. The ball's known size gives the scale.

This has not been checked against real strike marks, and the streak may move as loft changes.
So it only reports higher, lower, or about usual, and it is never sent to the coach.

Needs numpy and Pillow. Without them the rest of ForeAI works and this reports "unavailable".
"""

from __future__ import annotations

import json
import math
import re
import statistics
import threading
from pathlib import Path
from typing import Any

try:
    import numpy as np
    from PIL import Image, ImageFilter
except ImportError:
    np = None

PHOTO_FILE = "ballimpact.jpg"
SHOT_FILE = "shotinfo_ai.json"
BALL_RADIUS_MM = 42.67 / 2
BALL_LEVEL = 105
FRAME_PATTERN = "image1_{:04}.jpg"  # High-speed frames, about 0.4 ms apart.
MAX_FRAMES = 60
COMPARE_SHOTS = 40
MIN_COMPARE = 10
CLUB_PATTERN = re.compile(r"iron\d|wedge_")

_lock = threading.Lock()
_cache: dict[str, tuple[float, dict[str, float] | None]] = {}


def largest_component(mask: np.ndarray) -> np.ndarray:
    seen = np.zeros_like(mask)
    best: list[tuple[int, int]] = []
    height, width = mask.shape
    for start in zip(*np.nonzero(mask)):
        if seen[start]:
            continue
        seen[start] = True
        stack, found = [start], []
        while stack:
            y, x = stack.pop()
            found.append((y, x))
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < height and 0 <= nx < width and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        if len(found) > len(best):
            best = found
    out = np.zeros_like(mask)
    if best:
        ys, xs = zip(*best)
        out[list(ys), list(xs)] = True
    return out


def sample(pixels: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Bilinear lookup; points outside the picture come back as NaN."""
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    inside = (x0 >= 0) & (y0 >= 0) & (x0 < pixels.shape[1] - 1) & (y0 < pixels.shape[0] - 1)
    x0, y0 = np.where(inside, x0, 0), np.where(inside, y0, 0)
    fx, fy = x - x0, y - y0
    value = ((pixels[y0, x0] * (1 - fx) + pixels[y0, x0 + 1] * fx) * (1 - fy)
             + (pixels[y0 + 1, x0] * (1 - fx) + pixels[y0 + 1, x0 + 1] * fx) * fy)
    return np.where(inside, value, np.nan)


def fit_ball(pixels: np.ndarray) -> tuple[float, float, float] | None:
    """Circle through the steepest brightness drop along rays from the ball's center."""
    ball = largest_component(pixels > BALL_LEVEL)
    if ball.sum() < 800:
        return None
    ys, xs = np.nonzero(ball)
    cx, cy, r = xs.mean(), ys.mean(), math.sqrt(len(xs) / math.pi)
    angles = np.radians(np.arange(0, 360, 3))
    for _ in range(4):
        radii = np.arange(0.75 * r, 1.35 * r, 0.25)
        x = cx + np.outer(np.cos(angles), radii)
        y = cy + np.outer(np.sin(angles), radii)
        drop = np.nan_to_num(-np.gradient(sample(pixels, x, y), axis=1), nan=-1.0)
        peak = drop.argmax(axis=1)
        rows = np.arange(len(angles))
        strong = drop[rows, peak] > 0.3 * np.median(drop[rows, peak])
        pts = np.c_[x[rows, peak], y[rows, peak]][strong]
        keep = np.ones(len(pts), bool)
        for _ in range(8):
            p = pts[keep]
            a, b, c = np.linalg.lstsq(np.c_[2 * p, np.ones(len(p))], (p**2).sum(axis=1), rcond=None)[0]
            radius = math.sqrt(max(c + a * a + b * b, 1))
            error = np.abs(np.hypot(pts[:, 0] - a, pts[:, 1] - b) - radius)
            keep = error < max(0.8, 2 * np.median(error))
        cx, cy, r = a, b, radius
    return (cx, cy, r) if 20 < r < 50 and keep.mean() > 0.6 else None


def measure(photo: Path) -> dict[str, float] | None:
    """Ball circle, streak position, and streak angle, in upright photo pixels. None if unclear."""
    with Image.open(photo) as raw:
        image = raw.convert("L").rotate(180)
    pixels = np.asarray(image.filter(ImageFilter.GaussianBlur(1.2)), float)
    ball = fit_ball(pixels)
    if ball is None:
        return None
    cx, cy, r = ball
    yy, xx = np.mgrid[: pixels.shape[0], : pixels.shape[1]]
    distance = np.hypot(xx - cx, yy - cy)
    area = (distance > r + 4) & (distance < 2.6 * r) & (xx < cx - 0.2 * r)
    area &= (yy > cy - 0.9 * r) & (yy < cy + r)
    lift = np.where(area, pixels - np.asarray(image.filter(ImageFilter.MedianFilter(21)), float), 0)
    if lift.max() < 8:
        return None
    ys, xs = np.nonzero(largest_component(lift > 0.45 * lift.max()))
    if len(xs) < 12 or xs.min() < 3:
        return None
    points, weights = np.c_[xs, ys].astype(float), lift[ys, xs]
    center = np.average(points, axis=0, weights=weights)
    values, vectors = np.linalg.eigh(np.cov(points.T, aweights=weights))
    if math.sqrt(values[1] / max(values[0], 0.05)) < 1.8:
        return None
    up = vectors[:, 1] if vectors[1, 1] < 0 else -vectors[:, 1]
    angle = math.degrees(math.atan2(-up[0], -up[1]))
    if not 5 < angle < 75:
        return None
    return {
        "width": image.width, "height": image.height,
        "ball_x": float(cx), "ball_y": float(cy), "ball_r": float(r),
        "streak_x": float(center[0]), "streak_y": float(center[1]), "angle": angle,
        "offset_mm": float((np.array([cx, cy]) - center) @ up) * BALL_RADIUS_MM / r,
    }


def _measure_cached(folder: Path) -> dict[str, float] | None:
    photo = folder / PHOTO_FILE
    try:
        mtime = photo.stat().st_mtime
    except OSError:
        return None
    cached = _cache.get(str(photo))
    if cached and cached[0] == mtime:
        return cached[1]
    try:
        result = measure(photo)
    except (OSError, ValueError, np.linalg.LinAlgError):
        return None  # Possibly still being written, so don't remember it.
    _cache[str(photo)] = (mtime, result)
    return result


def frame_count(folder: Path) -> int:
    """How many high-speed frames VIEW saved, counting from 0 without gaps."""
    count = 0
    while count < MAX_FRAMES and (folder / FRAME_PATTERN.format(count)).is_file():
        count += 1
    return count


def club_name(folder: Path) -> str:
    """VIEW's own club name, such as iron7 or wedge_sand."""
    try:
        info = json.loads((folder / SHOT_FILE).read_text(encoding="utf-8-sig"))
        return str(info["user_info"]["club_name"]).lower()
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def _spread(values: list[float]) -> float:
    middle = statistics.median(values)
    return 1.4826 * statistics.median(abs(value - middle) for value in values)


def compare(shot: dict[str, float], others: list[dict[str, float]]) -> dict[str, Any]:
    """Place one shot among others with the same club."""
    if len(others) < MIN_COMPARE:
        return {"status": "few_shots", "compared": len(others)}
    angles = [other["angle"] for other in others]
    if abs(shot["angle"] - statistics.median(angles)) > max(8.0, 3 * _spread(angles)):
        return {"status": "unclear", "compared": len(others)}  # Probably followed the wrong line.
    offsets = sorted(other["offset_mm"] for other in others)
    position = (shot["offset_mm"] - statistics.median(offsets)) / max(_spread(offsets), 2.0)
    label = "higher" if position > 0.75 else "lower" if position < -0.75 else "usual"
    return {
        "status": "ok",
        "label": label,
        "position": max(-1.0, min(1.0, position / 3)),  # -1 low to 1 high, for drawing.
        "compared": len(others),
    }


def read_strike(shot_dir: Path, number: str) -> dict[str, Any]:
    """Strike reading for one saved shot, compared with recent shots of the same club."""
    folder = shot_dir / number
    club = club_name(folder)
    if not CLUB_PATTERN.match(club):
        return {"status": "unsupported"}
    base = {"club": club, "wedge": club.startswith("wedge"), "frames": frame_count(folder)}
    if np is None:
        return {**base, "status": "unavailable"}
    if not (folder / PHOTO_FILE).is_file():
        return {**base, "status": "no_photo"}
    with _lock:  # Measuring is heavy enough that two requests shouldn't repeat it.
        shot = _measure_cached(folder)
        if shot is None:
            return {**base, "status": "unclear"}
        others: list[dict[str, float]] = []
        numbers = (entry.name for entry in shot_dir.iterdir() if entry.name.isdigit())
        for name in sorted(numbers, key=int, reverse=True):
            if name == number or club_name(shot_dir / name) != club:
                continue
            other = _measure_cached(shot_dir / name)
            if other:
                others.append(other)
            if len(others) == COMPARE_SHOTS:
                break
    return {**base, "photo": shot, **compare(shot, others)}
