"""Local-only 127.0.0.1 HTTP sandbox server mirroring Coopanion /figure-frame CSP."""
from __future__ import annotations

import json
import mimetypes
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from .ui_assets import BUILTIN_WEB_FILES
from .validator import pack_file, validate_pack

PACK_CSP = "default-src 'none'"
EXTRA_MIME = {
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".atlas": "text/plain; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".png": "image/png",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".ogg": "audio/ogg",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
}


def guess_mime(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext in EXTRA_MIME:
        return EXTRA_MIME[ext]
    mt, _ = mimetypes.guess_type(path)
    return mt or "application/octet-stream"


def build_frame_csp(self_origin: str, pack: dict[str, Any] | None, strict_legacy: bool) -> str:
    own = "'none'"
    if not strict_legacy and pack and not pack.get("builtin"):
        own = f"{self_origin}/packs/{pack['id']}/"
    parts = [
        "sandbox allow-scripts",
        "default-src 'none'",
        f"script-src {self_origin}",
        f"img-src {self_origin} data: blob:",
        "style-src 'unsafe-inline'",
        f"connect-src {own}",
        f"frame-ancestors {self_origin} http://127.0.0.1:* http://localhost:*",
    ]
    return "; ".join(parts)


def load_pack_entry(pack_dir: Path, builtin: bool = False) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    res = validate_pack(pack_dir, builtin=builtin)
    if not res["ok"] or not res["manifest"]:
        return None, res
    m = res["manifest"]
    base = f"/web/{m['id']}/" if builtin else f"/packs/{m['id']}/"
    entry = {
        "id": m["id"],
        "dir": str(pack_dir.resolve()),
        "base": base,
        "builtin": builtin,
        "manifest": m,
        "skipped": res["skipped"],
    }
    return entry, res


def _figure_api_item(p: dict[str, Any]) -> dict[str, Any]:
    m = p["manifest"]
    return {
        "id": m["id"], "base": p["base"], "entry": m["entry"], "export": m["export"],
        "removable": not p["builtin"], "name": m["name"], "model": m.get("model"),
        "vocab": m["vocab"], "axes": m["axes"], "presets": m["presets"],
        "parts": m.get("parts", []), "bubble": m.get("bubble"), "can": m["can"],
        "moves": m["moves"], "needs": m["needs"], "thumb": m.get("thumb"),
        "sounds": m["sounds"], "effects": m["effects"], "voice": m["voice"],
    }


def _safe_under(root: Path, rel: str) -> Path | None:
    return pack_file(root, rel)


def create_sandbox_server(
    pack_dir: Path,
    port: int = 0,
    builtin: bool = False,
    host_web: Path | None = None,
    strict_csp_legacy: bool = False,
) -> tuple[ThreadingHTTPServer, dict[str, Any]]:
    entry, report = load_pack_entry(pack_dir, builtin=builtin)
    packs = [entry] if entry else []
    problems = [] if entry else [{"dir": pack_dir.name, "reason": report["error"]}]
    host_web_dir = host_web.resolve() if host_web else None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_bytes(
            self, status: int, body: bytes, ctype: str, csp: str | None = None, cors_null: bool = False,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if csp:
                self.send_header("Content-Security-Policy", csp)
            if cors_null and self.headers.get("Origin") == "null":
                self.send_header("Access-Control-Allow-Origin", "null")
                self.send_header("Vary", "Origin")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, raw, "application/json; charset=utf-8")

        def _serve_file(
            self,
            fp: Path,
            root: Path | None = None,
            csp: str | None = None,
            cors_null: bool = False,
            mime_name: str | None = None,
        ) -> None:
            resolved = Path(os.path.realpath(fp))
            if root is not None:
                root_real = Path(os.path.realpath(root))
                if resolved == root_real or not resolved.is_relative_to(root_real):
                    self._send_bytes(404, b"Not Found", "text/plain; charset=utf-8")
                    return
            if not resolved.is_file():
                self._send_bytes(404, b"Not Found", "text/plain; charset=utf-8")
                return
            ctype = guess_mime(mime_name or resolved.name)
            self._send_bytes(200, resolved.read_bytes(), ctype, csp=csp, cors_null=cors_null)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            req_path = parsed.path
            host_hdr = self.headers.get("Host") or f"127.0.0.1:{self.server.server_port}"
            self_origin = f"http://{host_hdr}"
            if req_path in ("/", "/workbench"):
                ct, txt = BUILTIN_WEB_FILES["workbench.html"]
                self._send_bytes(200, txt.encode("utf-8"), ct)
                return
            if req_path == "/api/figures":
                self._send_json(200, [_figure_api_item(p) for p in packs])
                return
            if req_path == "/api/figures/status":
                self._send_json(200, {
                    "importable": False, "max": 128 * 1024 * 1024, "depth": 6, "problems": problems,
                })
                return
            if req_path == "/figure-frame":
                q = parse_qs(parsed.query)
                pid = (q.get("pack") or [""])[0]
                hit = next((p for p in packs if p["id"] == pid), None)
                csp = build_frame_csp(self_origin, hit, strict_csp_legacy)
                if host_web_dir:
                    ff = _safe_under(host_web_dir, "figure-frame.html")
                    if ff is not None and ff.is_file():
                        self._serve_file(
                            ff, root=host_web_dir, csp=csp, mime_name="figure-frame.html",
                        )
                        return
                ct, txt = BUILTIN_WEB_FILES["figure-frame.html"]
                self._send_bytes(200, txt.encode("utf-8"), ct, csp=csp)
                return
            if req_path.startswith("/packs/"):
                parts = req_path.split("/")
                pid = parts[2] if len(parts) > 2 else ""
                rel = unquote("/".join(parts[3:]))
                hit = next((p for p in packs if p["id"] == pid and not p["builtin"]), None)
                fp = pack_file(Path(hit["dir"]), rel) if hit and rel else None
                if fp is None:
                    self._send_bytes(404, b"Not Found", "text/plain; charset=utf-8")
                    return
                self._serve_file(
                    fp, root=Path(hit["dir"]), csp=PACK_CSP, cors_null=True, mime_name=rel,
                )
                return
            if req_path.startswith("/web/"):
                rel = unquote(req_path[5:])
                if rel in ("workbench.html", "workbench.js"):
                    ct, txt = BUILTIN_WEB_FILES[rel]
                    self._send_bytes(200, txt.encode("utf-8"), ct)
                    return
                for p in packs:
                    pref = p["id"] + "/"
                    if p["builtin"] and rel.startswith(pref):
                        fp = pack_file(Path(p["dir"]), rel[len(pref):])
                        if fp is not None:
                            self._serve_file(
                                fp, root=Path(p["dir"]), cors_null=True, mime_name=rel,
                            )
                            return
                if host_web_dir:
                    fp = _safe_under(host_web_dir, rel)
                    if fp is not None and fp.is_file():
                        self._serve_file(
                            fp, root=host_web_dir, cors_null=True, mime_name=rel,
                        )
                        return
                if rel in BUILTIN_WEB_FILES:
                    ct, txt = BUILTIN_WEB_FILES[rel]
                    self._send_bytes(200, txt.encode("utf-8"), ct, cors_null=True)
                    return
            self._send_bytes(404, b"Not Found", "text/plain; charset=utf-8")

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    meta = {"port": srv.server_port, "pack": entry, "validation": report}
    return srv, meta


def start_background_server(
    pack_dir: Path,
    port: int = 0,
    builtin: bool = False,
    host_web: Path | None = None,
    strict_csp_legacy: bool = False,
) -> tuple[ThreadingHTTPServer, threading.Thread, dict[str, Any]]:
    srv, meta = create_sandbox_server(pack_dir, port, builtin, host_web, strict_csp_legacy)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, th, meta
