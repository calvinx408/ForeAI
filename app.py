"""ForeAI entry point: starts the OpenConnect listener and the local web app.

Run with: python app.py
"""

from __future__ import annotations

import argparse
from http.server import ThreadingHTTPServer

from foreai.config import DEFAULT_MODEL, OLLAMA_URL
from foreai.monitor import OpenConnectServer, local_ipv4
from foreai.state import AppState
from foreai.web import ForeAIRequestHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Ollama golf swing coach")
    parser.add_argument("--http-host", default="127.0.0.1")
    parser.add_argument("--http-port", type=int, default=8765)
    parser.add_argument("--openconnect-host", default="0.0.0.0")
    parser.add_argument("--openconnect-port", type=int, default=921)
    args = parser.parse_args()

    state = AppState()
    try:
        openconnect = OpenConnectServer(
            state, args.openconnect_host, args.openconnect_port
        )
    except OSError as exc:
        raise SystemExit(
            f"Could not start the OpenConnect listener on "
            f"{args.openconnect_host}:{args.openconnect_port}: {exc}. "
            "Close other software using that port or choose another port."
        ) from exc

    handler = type(
        "ForeAIHandler",
        (ForeAIRequestHandler,),
        {
            "state": state,
            "openconnect_host": args.openconnect_host,
            "openconnect_port": args.openconnect_port,
        },
    )
    try:
        http_server = ThreadingHTTPServer((args.http_host, args.http_port), handler)
    except OSError as exc:
        openconnect.stop()
        raise SystemExit(f"Could not start the local web app: {exc}") from exc

    openconnect.start()
    print(f"ForeAI coach: http://{args.http_host}:{args.http_port}")
    print(
        "OpenConnect v1: "
        f"{local_ipv4()}:{args.openconnect_port} "
        f"(listening on {args.openconnect_host})"
    )
    print(f"Ollama: {OLLAMA_URL} (default model: {DEFAULT_MODEL})")
    try:
        http_server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping ForeAI.")
    finally:
        http_server.server_close()
        openconnect.stop()


if __name__ == "__main__":
    main()
