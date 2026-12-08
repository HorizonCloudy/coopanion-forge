"""Headless CDP frame capture and runtime verification runner."""
from __future__ import annotations

import base64
import csv
import json
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from .cdp_client import CDPClient, find_browser_binary, wait_for_cdp_target
from .png_util import audit_frame_pixels, build_contact_sheet, decode_png_rgba, diff_frames
from .server import start_background_server

READY_TIMEOUT_S = 20.0


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _js_eval(cdp: CDPClient, expr: str, await_promise: bool = True) -> Any:
    res = cdp.call(
        "Runtime.evaluate",
        {"expression": expr, "awaitPromise": await_promise, "returnByValue": True},
    )
    if "exceptionDetails" in res:
        raise RuntimeError(f"JS exception: {res['exceptionDetails']}")
    return res.get("result", {}).get("value")


def _snap_stage(cdp: CDPClient, clip: dict[str, Any]) -> tuple[bytes, int, int, bytearray]:
    res = cdp.call(
        "Page.captureScreenshot",
        {"format": "png", "clip": {**clip, "scale": 1}},
    )
    raw = base64.b64decode(res["data"])
    w, h, rgba = decode_png_rgba(raw)
    return raw, w, h, rgba


def _write_telemetry_csv(rows: list[dict[str, Any]], out_path: Path) -> None:
    cols = ["tsMs", "frame", "tag", "mode", "x", "y", "facing", "boxW", "boxH", "events", "errors"]
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in cols})


def _write_unavailable(out_dir: Path, pack_dir: Path, reason: str) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rep = {
        "ok": False,
        "verdict": "BROWSER_UNAVAILABLE",
        "reason": reason,
        "packDir": str(pack_dir.resolve()),
        "readyMs": None,
        "errors": [reason],
    }
    (out_dir / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


def _pick_word(vocab: list[dict[str, Any]], kind: str, prefs: tuple[str, ...]) -> str | None:
    items = [w["id"] for w in vocab if w.get("kind") == kind]
    for p in prefs:
        if p in items:
            return p
    return items[0] if items else None


def _pick_alt_scheme(pack: dict[str, Any]) -> str | None:
    presets = pack.get("presets") or []
    if len(presets) > 1:
        return str(presets[1]["id"])
    axes = pack.get("axes") or []
    init_pick = presets[0].get("pick", {}) if presets else {}
    defaults = [
        str(init_pick.get(a["id"]) or a["options"][0]["id"])
        for a in axes
        if a.get("options")
    ]
    for idx, ax in enumerate(axes):
        opts = ax.get("options") or []
        if len(opts) > 1:
            alt = next((str(o["id"]) for o in opts if str(o["id"]) != defaults[idx]), None)
            if alt is not None:
                picks = list(defaults)
                picks[idx] = alt
                return "-".join(picks)
    return None


def _step_diff_metrics(
    w: int, h: int, rgba: bytes | bytearray, shots: list[dict[str, Any]],
    roi: tuple[int, int, int, int] | None = None,
) -> dict[str, int | float]:
    if not shots:
        return {"changedPx": 0, "changedRatio": 0.0, "diffFromIdlePx": 0, "diffFromIdleRatio": 0.0}
    adj = diff_frames(w, h, shots[-1]["rgba"], rgba, roi=roi)
    idle = diff_frames(w, h, shots[0]["rgba"], rgba, roi=roi)
    return {
        "changedPx": adj["changedPx"],
        "changedRatio": adj["changedRatio"],
        "diffFromIdlePx": idle["changedPx"],
        "diffFromIdleRatio": idle["changedRatio"],
    }


def _run_scenario(
    cdp: CDPClient, clip: dict[str, Any], pack: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    shots: list[dict[str, Any]] = []
    steps_meta: list[dict[str, Any]] = []
    vocab = pack.get("vocab") or []
    alt_scheme = _pick_alt_scheme(pack)
    expr_w = _pick_word(vocab, "expression", ("happy", "wink", "love", "surprised"))
    mot_w = _pick_word(vocab, "motion", ("jump", "wave", "hop", "sit"))

    def capture_step(tag: str, js: str) -> None:
        _js_eval(cdp, js)
        _, w, h, rgba = _snap_stage(cdp, clip)
        roi = (2, 2, w - 2, h - 2) if w > 8 and h > 8 else None
        audit = audit_frame_pixels(w, h, rgba, roi=roi)
        diff = _step_diff_metrics(w, h, rgba, shots, roi=roi)
        shots.append({"w": w, "h": h, "rgba": rgba, "label": f"{len(shots) + 1}:{tag} fg={audit['fgPixels']}"})
        steps_meta.append({"tag": tag, **audit, **diff})

    capture_step("idle", "window.__SANDBOX__.tickN(12, 1/30, true, 'idle')")
    if alt_scheme:
        js = f"(async()=>{{await window.__SANDBOX__.setScheme({json.dumps(alt_scheme)});"
        js += "await window.__SANDBOX__.tickN(10, 1/30, true, 'scheme');})()"
        capture_step(f"scheme_{alt_scheme[:10]}", js)
    if expr_w:
        js = f"(async()=>{{await window.__SANDBOX__.doWord({json.dumps(expr_w)});"
        js += "await window.__SANDBOX__.tickN(10, 1/30, true, 'expr');})()"
        capture_step(f"expr_{expr_w[:10]}", js)
    if mot_w:
        js = f"(async()=>{{await window.__SANDBOX__.doWord({json.dumps(mot_w)});"
        js += "await window.__SANDBOX__.tickN(12, 1/30, true, 'motion');})()"
        capture_step(f"mot_{mot_w[:10]}", js)
    if (pack.get("can") or {}).get("walk", True):
        js = "(async()=>{await window.__SANDBOX__.walkTo(160, false);"
        js += "await window.__SANDBOX__.tickN(18, 1/30, true, 'walk');})()"
        capture_step("walk_l", js)
    js_drag = "(async()=>{await window.__SANDBOX__.dragThrow();"
    js_drag += "await window.__SANDBOX__.tickN(10, 1/30, true, 'drag');})()"
    capture_step("drag_throw", js_drag)
    _js_eval(cdp, "window.__SANDBOX__.tickN(4, 1/30, false, 'nodraw')")
    js_ov = "(async()=>{window.__SANDBOX__.setOverlay(true);"
    js_ov += "await window.__SANDBOX__.tickN(6, 1/30, true, 'overlay');})()"
    capture_step("overlay", js_ov)
    return shots, steps_meta


def run_capture(
    pack_dir: Path,
    out_dir: Path,
    builtin: bool = False,
    host_web: Path | None = None,
    strict_csp_legacy: bool = False,
    browser: str | None = None,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    bin_path = find_browser_binary(browser)
    if not bin_path:
        return _write_unavailable(out_dir, pack_dir, "No Chrome/Chromium binary found")
    srv, _, meta = start_background_server(pack_dir, 0, builtin, host_web, strict_csp_legacy)
    if not meta["validation"]["ok"] or not meta["pack"]:
        srv.shutdown()
        srv.server_close()
        rep = {"ok": False, "verdict": "FAIL", "errors": [meta["validation"]["error"]], "validation": meta["validation"]}
        (out_dir / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        return rep
    profile_dir: Path | None = None
    proc: subprocess.Popen[bytes] | None = None
    cdp: CDPClient | None = None
    stage = "init"
    try:
        cdp_port = _free_port()
        profile_dir = Path(tempfile.mkdtemp(prefix="coopanion-sandbox-chrome-"))
        stage = "browser_launch"
        cmd = [
            bin_path, "--headless=new", f"--remote-debugging-port={cdp_port}",
            f"--user-data-dir={profile_dir}", "--no-first-run", "--no-default-browser-check",
            "--disable-background-networking", "--window-size=1040,620",
            "--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl",
            "--ignore-gpu-blocklist", "about:blank",
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        stage = "cdp_connect"
        cdp = CDPClient(wait_for_cdp_target(cdp_port, timeout_s=12.0, proc=proc))
        stage = "navigate"
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{meta['port']}/workbench?autorun=1"})
        stage = "wait_ready"
        deadline = time.monotonic() + READY_TIMEOUT_S
        st: dict[str, Any] = {}
        while time.monotonic() < deadline:
            st = _js_eval(cdp, "window.__SANDBOX__ ? window.__SANDBOX__.getState() : null", False) or {}
            if st.get("ready") or st.get("errors"):
                break
            time.sleep(0.15)
        clip = _js_eval(cdp, "(()=>{const r=document.getElementById('stage').getBoundingClientRect();"
                        "return {x:r.x,y:r.y,width:r.width,height:r.height};})()", False)
        shots: list[dict[str, Any]] = []
        steps_meta: list[dict[str, Any]] = []
        stage = "scenario"
        if st.get("ready") and not st.get("errors"):
            shots, steps_meta = _run_scenario(cdp, clip, meta["pack"]["manifest"])
        stage = "finalize"
        st = _js_eval(cdp, "window.__SANDBOX__.getState()", False) or st
        sheet_path = out_dir / "contact_sheet.png"
        csv_path = out_dir / "telemetry.csv"
        if shots:
            build_contact_sheet(shots, sheet_path, title=f"{meta['pack']['id']} SANDBOX CAPTURE")
        _write_telemetry_csv(st.get("telemetry") or [], csv_path)
        plain = [s for s in steps_meta if s["tag"] != "overlay"]
        max_fg = max((s["fgPixels"] for s in plain), default=0)
        max_diff = max((s["changedPx"] for s in plain), default=0)
        errs = list(st.get("errors") or [])
        if not st.get("ready"):
            errs.append("READY_TIMEOUT_OR_NOT_READY")
        ok_ready = (st.get("readyMs") or 99999) < 20000
        verdict = "PASS" if (not errs and ok_ready and max_fg > 0 and max_diff > 0) else "FAIL"
        rep = {
            "ok": verdict == "PASS", "verdict": verdict, "packId": meta["pack"]["id"],
            "mode": "host-web" if host_web else "builtin-shim", "builtin": builtin,
            "readyMs": st.get("readyMs"), "frameCount": st.get("frameCount", 0),
            "noDrawCount": st.get("noDrawCount", 0), "schemeAcks": st.get("schemeAcks", 0),
            "touchAccepted": st.get("touchAccepted", 0), "touchRejected": st.get("touchRejected", 0),
            "maxFgPixels": max_fg, "maxChangedPx": max_diff, "errors": errs,
            "steps": steps_meta, "contactSheet": str(sheet_path) if shots else None,
            "telemetryCsv": str(csv_path), "validation": {"skipped": meta["validation"]["skipped"]},
        }
        (out_dir / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        return rep
    except Exception as exc:
        unavail = stage == "browser_launch" or (stage == "cdp_connect" and proc is not None and proc.poll() is not None)
        verdict = "BROWSER_UNAVAILABLE" if unavail else "FAIL"
        rep = {
            "ok": False, "verdict": verdict, "stage": stage, "packId": meta["pack"]["id"],
            "mode": "host-web" if host_web else "builtin-shim", "builtin": builtin,
            "readyMs": None, "errors": [f"{stage}: {exc}"],
        }
        (out_dir / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        return rep
    finally:
        if cdp:
            cdp.close()
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        srv.shutdown()
        srv.server_close()
        if profile_dir is not None:
            shutil.rmtree(profile_dir, ignore_errors=True)
