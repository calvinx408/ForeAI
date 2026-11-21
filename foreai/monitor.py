"""GSPro OpenConnect v1 listener: receives shots and answers readiness and heartbeat messages."""

from __future__ import annotations

import json
import socket
import threading
from typing import Any

from foreai.config import CLUB_CODES, MAX_OPENCONNECT_BUFFER
from foreai.shots import ShotDataError, is_heartbeat, is_ready_only, normalize_shot
from foreai.state import AppState


def extract_json_objects(buffer: bytes) -> tuple[list[bytes], bytes]:
    objects: list[bytes] = []
    start: int | None = None
    depth = 0
    in_string = False
    escape = False

    for index, byte in enumerate(buffer):
        if in_string:
            if escape:
                escape = False
            elif byte == 0x5C:
                escape = True
            elif byte == 0x22:
                in_string = False
            continue
        if byte == 0x22:
            in_string = True
        elif byte == 0x7B:
            if depth == 0:
                start = index
            depth += 1
        elif byte == 0x7D and depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                objects.append(buffer[start : index + 1])
                start = None

    remainder = buffer[start:] if start is not None else b""
    return objects, remainder

def _response(code: int, message: str, **extra: Any) -> bytes:
    body = {"Code": code, "Message": message, **extra}
    return (json.dumps(body, separators=(",", ":")) + "\n").encode("utf-8")

class OpenConnectServer(threading.Thread):
    def __init__(self, state: AppState, host: str, port: int) -> None:
        super().__init__(name="openconnect-server", daemon=True)
        self.state = state
        self.host = host
        self.port = port
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind((host, port))
        self.port = self.listener.getsockname()[1]
        self.listener.listen()
        self.listener.settimeout(1)
        self.stopping = threading.Event()

    def run(self) -> None:
        while not self.stopping.is_set():
            try:
                connection, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                if self.stopping.is_set():
                    break
                raise
            threading.Thread(
                target=self._handle_client, args=(connection,), daemon=True
            ).start()

    def stop(self) -> None:
        self.stopping.set()
        self.listener.close()

    def _handle_client(self, connection: socket.socket) -> None:
        with connection:
            connection.settimeout(30)
            with self.state.lock:
                self.state.openconnect_clients += 1
            buffer = b""
            try:
                while True:
                    try:
                        chunk = connection.recv(65536)
                    except socket.timeout:
                        continue
                    if not chunk:
                        break
                    buffer += chunk
                    if len(buffer) > MAX_OPENCONNECT_BUFFER:
                        connection.sendall(_response(501, "OpenConnect message too large"))
                        break
                    messages, buffer = extract_json_objects(buffer)
                    for message in messages:
                        self._handle_message(connection, message)
            except (ConnectionError, OSError):
                pass
            finally:
                with self.state.lock:
                    self.state.openconnect_clients -= 1

    def _handle_message(self, connection: socket.socket, message: bytes) -> None:
        try:
            payload = json.loads(message.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            connection.sendall(_response(501, "Invalid JSON"))
            return
        if not isinstance(payload, dict):
            connection.sendall(_response(501, "Expected a JSON object"))
            return
        if is_heartbeat(payload):
            connection.sendall(_response(200, "HeartBeat"))
            return
        if is_ready_only(payload):
            with self.state.lock:
                club_code = CLUB_CODES[self.state.selected_club]
            connection.sendall(
                _response(
                    201,
                    "GSPro Player Information",
                    Player={"Handed": "RH", "Club": club_code},
                )
            )
            return
        try:
            shot = normalize_shot(payload)
        except ShotDataError as exc:
            connection.sendall(_response(501, str(exc)))
            return
        device = payload.get("DeviceID", "OpenConnect monitor")
        device_name = device if isinstance(device, str) and device else "OpenConnect monitor"
        with self.state.lock:
            self.state.last_device = device_name
            club = self.state.selected_club
        self.state.add_shot(shot, device_name, club=club)
        connection.sendall(_response(200, "Shot received successfully"))

def local_ipv4() -> str:
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 1))
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()
