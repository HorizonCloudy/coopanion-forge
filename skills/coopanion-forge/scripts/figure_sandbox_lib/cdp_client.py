"""Minimal zero-dependency RFC6455 WebSocket + CDP client over 127.0.0.1."""
from __future__ import annotations

import base64
import http.client
import json
import os
import shutil
import socket
import struct
import time
from typing import Any
from urllib.parse import urlparse


def find_browser_binary(override: str | None = None) -> str | None:
    if override:
        p = shutil.which(override) or (override if os.path.isfile(override) else None)
        return p
    for name in (
        "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge",
    ):
        found = shutil.which(name)
        if found:
            return found
    return None


def cdp_http_json(port: int, path: str, timeout: float = 5.0) -> Any:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        body = resp.read()
        if resp.status != 200:
            raise RuntimeError(f"CDP HTTP {resp.status} on {path}")
        return json.loads(body.decode("utf-8"))
    finally:
        conn.close()


def wait_for_cdp_target(port: int, timeout_s: float = 12.0, proc: Any = None) -> str:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc is not None and proc.poll() is not None:
            raise RuntimeError(f"Browser exited early with code {proc.returncode}")
        try:
            targets = cdp_http_json(port, "/json/list", timeout=1.5)
            for t in targets:
                if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                    return str(t["webSocketDebuggerUrl"])
        except Exception:
            pass
        time.sleep(0.15)
    raise TimeoutError(f"Timed out waiting for CDP target on 127.0.0.1:{port}")


class CDPClient:
    def __init__(self, ws_url: str, timeout: float = 25.0) -> None:
        u = urlparse(ws_url)
        host = u.hostname or "127.0.0.1"
        port = u.port or 80
        path = (u.path or "/") + ("?" + u.query if u.query else "")
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("WebSocket handshake closed")
            buf += chunk
        head, rest = buf.split(b"\r\n\r\n", 1)
        if b"101" not in head.split(b"\r\n", 1)[0]:
            raise ConnectionError("WebSocket upgrade rejected")
        self._buf = bytearray(rest)
        self._next_id = 0

    def close(self) -> None:
        try:
            self.sock.close()
        except Exception:
            pass

    def _read_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("WebSocket closed unexpectedly")
            self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _send_frame(self, payload: bytes, opcode: int = 0x1) -> None:
        mask = os.urandom(4)
        ln = len(payload)
        hdr = bytearray([0x80 | opcode])
        if ln < 126:
            hdr.append(0x80 | ln)
        elif ln < 65536:
            hdr.append(0x80 | 126)
            hdr.extend(struct.pack(">H", ln))
        else:
            hdr.append(0x80 | 127)
            hdr.extend(struct.pack(">Q", ln))
        hdr.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        self.sock.sendall(bytes(hdr) + masked)

    def _recv_message(self) -> str:
        while True:
            b0, b1 = self._read_exact(2)
            op = b0 & 0x0F
            ln = b1 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", self._read_exact(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", self._read_exact(8))[0]
            if b1 & 0x80:
                m = self._read_exact(4)
                raw = self._read_exact(ln)
                data = bytes(b ^ m[i & 3] for i, b in enumerate(raw))
            else:
                data = self._read_exact(ln)
            if op == 0x9:
                self._send_frame(data, opcode=0xA)
                continue
            if op == 0x8:
                raise ConnectionError("WebSocket closed by browser")
            if op in (0x1, 0x2):
                return data.decode("utf-8")

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._next_id += 1
        cid = self._next_id
        msg = {"id": cid, "method": method, "params": params or {}}
        self._send_frame(json.dumps(msg).encode("utf-8"))
        while True:
            pkt = json.loads(self._recv_message())
            if pkt.get("id") == cid:
                if "error" in pkt:
                    raise RuntimeError(f"CDP error on {method}: {pkt['error']}")
                return pkt.get("result", {})
