"""Paths, limits, and defaults shared across ForeAI."""

from __future__ import annotations

import os
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

WEB_ROOT = ROOT / "static"

MAX_REQUEST_BYTES = 1_000_000

UNEEKOR_SHOT_DIR = Path(
    os.environ.get(
        "UNEEKOR_SHOT_DIR",
        Path.home() / "AppData" / "LocalLow" / "UNEEKOR" / "VIEW" / "ShotData",
    )
)

DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3-coder:30b")

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")

CLUB_CODES = {
    "Driver": "DR",
    "3 Wood": "3W",
    "5 Wood": "5W",
    "3 Hybrid": "3H",
    "4 Hybrid": "4H",
    "5 Hybrid": "5H",
    "4 Iron": "4I",
    "5 Iron": "5I",
    "6 Iron": "6I",
    "7 Iron": "7I",
    "8 Iron": "8I",
    "9 Iron": "9I",
    "Pitching Wedge": "PW",
    "Gap Wedge": "GW",
    "Sand Wedge": "SW",
    "Lob Wedge": "LW",
}

MAX_QUESTION = 500

MAX_HISTORY_TURNS = 6

ASSET_CONTENT_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".woff2": "font/woff2",
}
