"""Sign in to EstateApp with an email and a password."""

import base64
import hashlib
import json
import os
import socket
import ssl
from collections.abc import Callable
from urllib.parse import urlparse

from raksa.client import EstateAppError


def handshake_request(host: str) -> str:
    lines = [
        "GET /websocket HTTP/1.1",
        f"Host: {host}",
        "Upgrade: websocket",
        "Connection: Upgrade",
        f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}",
        "Sec-WebSocket-Version: 13",
        f"Origin: https://{host}",
    ]
    trust = os.environ.get("RAKSA_EA_2FA_TRUST")
    if trust:
        lines.append(f"Cookie: ea_2fa_trust={trust}")
    return "\r\n".join(lines) + "\r\n\r\n"


def sign_in_with_password(
    *,
    email: str,
    password: str,
    base_url: str,
    connection=None,
) -> str:
    """Ask EstateApp for a new login token. The caller sends the two-factor cookie when it is set."""
    meteor = connection or _open(base_url)
    try:
        meteor.send(json.dumps({"msg": "connect", "version": "1", "support": ["1", "pre2", "pre1"]}))
        _next(meteor, lambda message: message.get("msg") == "connected")
        meteor.send(json.dumps(_login_call(email, password)))
        result = _next(meteor, lambda message: message.get("msg") == "result" and message.get("id") == "1")
    finally:
        meteor.close()
    error = result.get("error")
    if error:
        reason = error.get("reason") or error.get("message") or "login failed"
        raise EstateAppError(f"EstateApp login failed: {reason}")
    token = (result.get("result") or {}).get("token")
    if not token:
        raise EstateAppError("EstateApp returned no login token")
    return token


def _login_call(email: str, password: str) -> dict:
    return {
        "msg": "method",
        "method": "login",
        "id": "1",
        "params": [
            {
                "user": {"email": email},
                "password": {
                    "digest": hashlib.sha256(password.encode()).hexdigest(),
                    "algorithm": "sha-256",
                },
            }
        ],
    }


def _next(connection, done: Callable[[dict], bool]) -> dict:
    while True:
        message = json.loads(connection.recv())
        if message.get("msg") == "ping":
            connection.send(json.dumps({"msg": "pong"}))
            continue
        if done(message):
            return message


class _MeteorConnection:
    def __init__(self, sock: socket.socket, pending: bytes) -> None:
        self._sock = sock
        self._pending = pending

    def send(self, message: str) -> None:
        payload = message.encode()
        mask = os.urandom(4)
        header = bytearray([0x81])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(length.to_bytes(2, "big"))
        else:
            header.append(0x80 | 127)
            header.extend(length.to_bytes(8, "big"))
        masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
        self._sock.sendall(bytes(header) + mask + masked)

    def recv(self) -> str:
        opcode, data = self._frame()
        if opcode == 0x8:
            raise EstateAppError("EstateApp closed the login connection")
        if opcode != 0x1:
            raise EstateAppError("EstateApp sent a login frame that is not text")
        return data.decode()

    def close(self) -> None:
        self._sock.close()

    def _frame(self) -> tuple[int, bytes]:
        first, second = self._exact(2)
        opcode = first & 0x0F
        length = second & 0x7F
        if length == 126:
            length = int.from_bytes(self._exact(2), "big")
        elif length == 127:
            length = int.from_bytes(self._exact(8), "big")
        if second & 0x80:
            mask = self._exact(4)
            data = bytes(byte ^ mask[index % 4] for index, byte in enumerate(self._exact(length)))
        else:
            data = self._exact(length)
        return opcode, data

    def _exact(self, count: int) -> bytes:
        buffer = b""
        while len(buffer) < count:
            if self._pending:
                take = self._pending[: count - len(buffer)]
                self._pending = self._pending[len(take):]
                buffer += take
                continue
            chunk = self._sock.recv(count - len(buffer))
            if not chunk:
                raise EstateAppError("EstateApp closed the login connection")
            buffer += chunk
        return buffer


def _open(base_url: str) -> _MeteorConnection:
    parsed = urlparse(base_url)
    host = parsed.hostname or "app.estateapp.com"
    port = parsed.port or 443
    raw = socket.create_connection((host, port), timeout=30)
    tls = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
    tls.sendall(handshake_request(host).encode())
    buffer = b""
    while b"\r\n\r\n" not in buffer:
        chunk = tls.recv(4096)
        if not chunk:
            raise EstateAppError("EstateApp closed the login connection")
        buffer += chunk
    head, pending = buffer.split(b"\r\n\r\n", 1)
    if b" 101 " not in head.split(b"\r\n", 1)[0]:
        raise EstateAppError("EstateApp refused the login connection")
    return _MeteorConnection(tls, pending)
