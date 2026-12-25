"""Measure every saved iron and wedge impact photo and write the results to a CSV.

For checking foreai/strike.py against real strike marks. Reads shot folders only.

    python scripts/strike_prototype.py --out C:/some/folder/strikes.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from foreai import strike  # noqa: E402
from foreai.config import UNEEKOR_SHOT_DIR  # noqa: E402


def process(folder: Path) -> dict | None:
    club = strike.club_name(folder)
    photo = folder / strike.PHOTO_FILE
    if not strike.CLUB_PATTERN.match(club) or not photo.is_file():
        return None
    return {"shot": folder.name, "club": club, **(strike.measure(photo) or {})}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--shots", type=Path, default=UNEEKOR_SHOT_DIR)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    folders = sorted((f for f in args.shots.iterdir() if f.name.isdigit()), key=lambda f: int(f.name))
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = [row for row in pool.map(process, folders, chunksize=8) if row]
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        fields = ["shot", "club", "offset_mm", "angle", "ball_x", "ball_y", "ball_r", "streak_x", "streak_y"]
        writer = csv.DictWriter(handle, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Measured {sum('offset_mm' in row for row in rows)} of {len(rows)} photos: {args.out}")


if __name__ == "__main__":
    main()
