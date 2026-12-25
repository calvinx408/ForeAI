"""Shots already saved by Uneekor VIEW, read from its ShotData folder and grouped into sessions."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from foreai.config import CLUB_CODES
from foreai.uneekor import SHOT_FILE, parse_shot_info, usable

PROSHOT_FILE = "ProShotInfo.json"
VIEW_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# Parsed shots, keyed by file path. An entry is reused until the file changes.
_cache: dict[str, tuple[float, dict[str, Any]]] = {}


def _utc_iso(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    try:
        return datetime.strptime(value, VIEW_TIME_FORMAT).replace(tzinfo=timezone.utc).isoformat(timespec="seconds")
    except ValueError:
        return ""


def app_club_name(name: str) -> str:
    """ForeAI's name for a VIEW club such as IRON7 or WEDGE_52, or a tidied name if it has none."""
    text = name.strip().upper()
    match = re.fullmatch(r"(WOOD|HYBRID|IRON)_?(\d+)", text)
    if match:
        club = f"{match.group(2)} {match.group(1).title()}"
        return club if club in CLUB_CODES else name.title()
    named = {
        "WEDGE_PITCHING": "Pitching Wedge", "WEDGE_GAP": "Gap Wedge",
        "WEDGE_SAND": "Sand Wedge", "WEDGE_LOB": "Lob Wedge",
    }
    if text in named:
        return named[text]
    match = re.fullmatch(r"WEDGE_(\d{2})", text)
    if match:
        loft = int(match.group(1))
        return ("Pitching" if loft < 49 else "Gap" if loft < 54 else "Sand" if loft < 58 else "Lob") + " Wedge"
    return name.title()


def _club_name(folder: Path) -> str:
    try:
        info = json.loads((folder / PROSHOT_FILE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    name = info.get("ClubName") if isinstance(info, dict) else None
    return app_club_name(name) if isinstance(name, str) else ""


def read_shot(folder: Path) -> dict[str, Any] | None:
    """Return one saved shot as a summary, or None if it's missing, unfinished, or unusable."""
    path = folder / SHOT_FILE
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    cached = _cache.get(str(path))
    if cached and cached[0] == mtime:
        return cached[1]

    try:
        info = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(info, dict):
        return None
    shot = parse_shot_info(info)
    if not shot or not usable(shot):
        return None

    meta = info.get("info") if isinstance(info.get("info"), dict) else {}
    summary = {
        "number": folder.name,
        "club": _club_name(folder),
        "shot_time": _utc_iso(meta.get("shot_date_time")),
        "session_id": str(meta.get("session_id") or ""),
        "session_name": str(meta.get("session_name") or "") or "Session",
        "shot": shot,
    }
    _cache[str(path)] = (mtime, summary)
    return summary


def load_shots(shot_dir: Path) -> list[dict[str, Any]]:
    """All usable saved shots, oldest first by shot number."""
    try:
        folders = [entry for entry in shot_dir.iterdir() if entry.is_dir() and entry.name.isdigit()]
    except OSError:
        return []
    folders.sort(key=lambda entry: int(entry.name))
    shots = [read_shot(folder) for folder in folders]
    return [shot for shot in shots if shot is not None]


def sessions(shot_dir: Path) -> list[dict[str, Any]]:
    """Sessions newest first, each with its name, first shot time, and shot count."""
    groups: dict[str, dict[str, Any]] = {}
    for shot in load_shots(shot_dir):
        key = shot["session_id"] or shot["session_name"]
        group = groups.setdefault(
            key,
            {"id": key, "name": shot["session_name"], "started": shot["shot_time"], "count": 0},
        )
        group["count"] += 1
        if shot["shot_time"] and (not group["started"] or shot["shot_time"] < group["started"]):
            group["started"] = shot["shot_time"]
    return sorted(groups.values(), key=lambda group: group["started"], reverse=True)


def session_shots(shot_dir: Path, session_id: str) -> list[dict[str, Any]]:
    """The shots in one session, oldest first."""
    return [
        shot
        for shot in load_shots(shot_dir)
        if (shot["session_id"] or shot["session_name"]) == session_id
    ]
