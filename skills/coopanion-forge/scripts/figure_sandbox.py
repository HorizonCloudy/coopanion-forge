#!/usr/bin/env python3
"""Coopanion figure pack sandbox CLI: validate, serve, capture, and --self-test."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from figure_sandbox_lib.cdp_capture import run_capture  # noqa: E402
from figure_sandbox_lib.selftest import run_self_test  # noqa: E402
from figure_sandbox_lib.server import create_sandbox_server  # noqa: E402
from figure_sandbox_lib.validator import validate_pack  # noqa: E402


def _cmd_validate(args: argparse.Namespace) -> int:
    res = validate_pack(Path(args.pack), builtin=args.builtin)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


def _cmd_serve(args: argparse.Namespace) -> int:
    host_web = Path(args.host_web).resolve() if args.host_web else None
    srv, meta = create_sandbox_server(
        Path(args.pack),
        port=args.port,
        builtin=args.builtin,
        host_web=host_web,
        strict_csp_legacy=args.strict_csp_legacy,
    )
    if not meta["validation"]["ok"]:
        srv.server_close()
        print(json.dumps(meta["validation"], ensure_ascii=False, indent=2))
        return 1
    url = f"http://127.0.0.1:{meta['port']}/workbench"
    print(f"Sandbox serving {meta['pack']['id']} at {url}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        srv.server_close()
    return 0


def _cmd_capture(args: argparse.Namespace) -> int:
    host_web = Path(args.host_web).resolve() if args.host_web else None
    rep = run_capture(
        pack_dir=Path(args.pack),
        out_dir=Path(args.out),
        builtin=args.builtin,
        host_web=host_web,
        strict_csp_legacy=args.strict_csp_legacy,
        browser=args.browser,
    )
    summary = {
        k: rep.get(k)
        for k in ("verdict", "packId", "readyMs", "frameCount", "errors", "contactSheet", "telemetryCsv")
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if rep.get("verdict") == "BROWSER_UNAVAILABLE":
        return 2
    return 0 if rep.get("verdict") == "PASS" else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Coopanion figure pack sandbox CLI")
    p.add_argument("--self-test", action="store_true", help="Run zero-browser CI self-test")
    sub = p.add_subparsers(dest="cmd")

    v = sub.add_parser("validate", help="Validate figure.json and pack paths")
    v.add_argument("pack", help="Path to figure pack directory")
    v.add_argument("--builtin", action="store_true", help="Validate as built-in pack")

    s = sub.add_parser("serve", help="Start 127.0.0.1 sandbox workbench server")
    s.add_argument("pack", help="Path to figure pack directory")
    s.add_argument("--port", type=int, default=0, help="Loopback port (0 = auto)")
    s.add_argument("--builtin", action="store_true", help="Serve as built-in pack")
    s.add_argument("--host-web", default=None, help="Optional host desktop-pet web/ directory")
    s.add_argument("--strict-csp-legacy", action="store_true", help="Use connect-src 'none' legacy CSP")

    c = sub.add_parser("capture", help="Run headless CDP capture and export report/sheet/csv")
    c.add_argument("pack", help="Path to figure pack directory")
    c.add_argument("--out", required=True, help="Output directory for artifacts")
    c.add_argument("--builtin", action="store_true", help="Serve as built-in pack")
    c.add_argument("--host-web", default=None, help="Optional host desktop-pet web/ directory")
    c.add_argument("--strict-csp-legacy", action="store_true", help="Use connect-src 'none' legacy CSP")
    c.add_argument("--browser", default=None, help="Explicit Chrome/Chromium binary path")
    return p


def main(argv: list[str] | None = None) -> int:
    t0 = time.monotonic()
    args = build_parser().parse_args(argv)
    if args.self_test:
        ok, lines = run_self_test()
        for ln in lines:
            print(ln)
        print(f"Done in {(time.monotonic() - t0):.2f}s")
        return 0 if ok else 1
    if args.cmd == "validate":
        return _cmd_validate(args)
    if args.cmd == "serve":
        return _cmd_serve(args)
    if args.cmd == "capture":
        return _cmd_capture(args)
    build_parser().print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
