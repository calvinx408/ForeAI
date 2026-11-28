"""ForeAI entry point: watches Uneekor VIEW's shot folder and serves the local web app.

Run with: python app.py
"""

from __future__ import annotations

import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path

from foreai.config import DEFAULT_MODEL, OLLAMA_URL, UNEEKOR_SHOT_DIR
from foreai.state import AppState
from foreai.uneekor import ShotFolderWatcher
from foreai.web import ForeAIRequestHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Ollama golf swing coach for Uneekor VIEW")
    parser.add_argument("--http-host", default="127.0.0.1")
    parser.add_argument("--http-port", type=int, default=8765)
    parser.add_argument(
        "--shot-dir",
        type=Path,
        default=UNEEKOR_SHOT_DIR,
        help="Uneekor VIEW ShotData folder to watch",
    )
    args = parser.parse_args()

    state = AppState()
    watcher = ShotFolderWatcher(state, args.shot_dir)
    handler = type(
        "ForeAIHandler",
        (ForeAIRequestHandler,),
        {"state": state, "watcher": watcher, "shot_dir": args.shot_dir},
    )
    try:
        http_server = ThreadingHTTPServer((args.http_host, args.http_port), handler)
    except OSError as exc:
        raise SystemExit(f"Could not start the local web app: {exc}") from exc

    watcher.start()
    print(f"ForeAI coach: http://{args.http_host}:{args.http_port}")
    if args.shot_dir.is_dir():
        print(f"Watching Uneekor VIEW shots in: {args.shot_dir}")
    else:
        print(f"Uneekor VIEW shot folder not found: {args.shot_dir}")
        print("Start Uneekor VIEW once so it creates the folder, or pass --shot-dir.")
    print(f"Ollama: {OLLAMA_URL} (default model: {DEFAULT_MODEL})")
    try:
        http_server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping ForeAI.")
    finally:
        http_server.server_close()
        watcher.stop()


if __name__ == "__main__":
    main()
