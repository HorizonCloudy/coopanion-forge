"""Zero-browser CI self-test for validator, HTTP sandbox server, and PNG utils."""
from __future__ import annotations

import http.client
import json
import tempfile
from pathlib import Path
from typing import Any

import os
from .cdp_capture import _pick_alt_scheme, _step_diff_metrics, run_capture
from .png_util import audit_frame_pixels, build_contact_sheet, decode_png_rgba, diff_frames, encode_png_rgba
from .server import start_background_server
from .validator import inside, pack_file, validate_pack


def _base_manifest() -> dict[str, Any]:
    return {
        "manifest": 2, "api": 2, "id": "demo-pet", "version": "1.0.0",
        "name": {"zh": "示例", "en": "Demo"},
        "about": {"zh": "测试形象", "en": "Demo figure"},
        "entry": "figure.js", "export": "createDemo",
        "axes": [{"id": "coat", "name": {"en": "Coat"}, "options": [
            {"id": "blue", "name": {"en": "Blue"}}, {"id": "pink", "name": {"en": "Pink"}},
        ]}],
        "presets": [{"id": "classic", "pick": {"coat": "blue"}, "name": {"en": "Classic"}}],
        "parts": [{"id": "head", "name": {"en": "Head"}}],
        "vocab": [{"id": "happy", "kind": "expression", "names": {"en": ["smile"]},
                   "about": {"en": "Happy face"}, "seconds": 2.0}],
        "sounds": {}, "can": {"walk": True}, "moves": [], "needs": ["windows"],
        "voice": {"pitch": 1.0}, "effects": {"reach": 1.0},
    }


def _write_pack(root: Path, manifest: dict[str, Any]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "figure.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    (root / "figure.js").write_text("export function createDemo(){return {};}\n", encoding="utf-8")
    return root


def _http_get(port: int, path: str, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5.0)
    try:
        conn.request("GET", path, headers=headers or {})
        r = conn.getresponse()
        hdrs = {k.lower(): v for k, v in r.getheaders()}
        return r.status, hdrs, r.read()
    finally:
        conn.close()


def run_self_test() -> tuple[bool, list[str]]:
    checks: list[tuple[str, bool, str]] = []

    def rec(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, ok, detail))

    with tempfile.TemporaryDirectory(prefix="figure-sandbox-st-") as td:
        tmp = Path(td)
        good = _write_pack(tmp / "good", _base_manifest())
        r_good = validate_pack(good)
        rec("valid_pack_pass", r_good["ok"] and not r_good["skipped"], str(r_good.get("error")))

        # Hard rejections
        bad_cases: list[tuple[str, Any]] = [
            ("reject_coo_non_builtin", lambda m: m.__setitem__("id", "coo")),
            ("reject_api_3", lambda m: m.__setitem__("api", 3)),
            ("reject_entry_traversal", lambda m: m.__setitem__("entry", "../x.js")),
            ("reject_option_hyphen", lambda m: (
                m["axes"][0]["options"][0].__setitem__("id", "bad-id"),
                m["presets"][0]["pick"].__setitem__("coat", "bad-id"),
            )),
            ("reject_vocab_dup", lambda m: m["vocab"].append(
                {"id": "joy", "kind": "expression", "names": {"en": ["smile"]},
                 "about": {"en": "dup"}, "seconds": 1.0})),
            ("reject_bad_part", lambda m: m.__setitem__("parts", [{"id": "BAD", "name": {"en": "X"}}])),
            ("reject_move_default_target", lambda m: m.__setitem__("moves", [
                {"id": "left", "name": {"en": "L"}, "about": {"en": "L"}, "params": []}])),
        ]
        for cname, mut in bad_cases:
            m = _base_manifest()
            mut(m)
            res = validate_pack(_write_pack(tmp / cname, m))
            err_s = str(res.get("error") or "")
            ok_rej = (not res["ok"]) and (cname != "reject_option_hyphen" or err_s.startswith("badOption:"))
            rec(cname, ok_rej, err_s)

        rec("inside_reject_scheme", not inside("http://x/a.js") and not inside("/abs.js"))

        # Soft skips (incl. non-string kind & sounds.repeat contract)
        soft_dir = tmp / "soft"
        soft_dir.mkdir(parents=True, exist_ok=True)
        (soft_dir / "ok.ogg").write_bytes(b"OggS")
        m_soft = _base_manifest()
        m_soft["vocab"].append({"id": "extra", "kind": "future-kind", "about": {"en": "x"}, "seconds": 1.0})
        m_soft["vocab"].append({"id": "badk1", "kind": [], "about": {"en": "x"}, "seconds": 1.0})
        m_soft["vocab"].append({"id": "badk2", "kind": {}, "about": {"en": "x"}, "seconds": 1.0})
        m_soft["needs"] = ["windows", "future-need"]
        m_soft["can"] = {"walk": "yes"}
        m_soft["sounds"] = {
            "tap": {"file": "missing.ogg", "kind": "touch", "volume": 0.5},
            "okRep": {"file": "ok.ogg", "kind": "touch", "volume": 0.8, "repeat": "restart"},
            "badRepBool": {"file": "ok.ogg", "kind": "move", "volume": 0.8, "repeat": True},
            "badRepTalk": {"file": "ok.ogg", "kind": "talk", "volume": 0.8, "repeat": "overlap"},
        }
        r_soft = validate_pack(_write_pack(soft_dir, m_soft))
        snds = (r_soft.get("manifest") or {}).get("sounds", {})
        rep_ok = (
            snds.get("okRep", {}).get("repeat") == "restart"
            and "repeat" not in snds.get("badRepBool", {})
            and "repeat" not in snds.get("badRepTalk", {})
        )
        rec("soft_skip_loads", r_soft["ok"] and len(r_soft["skipped"]) == 8 and rep_ok, str(r_soft["skipped"]))

        # Symlink escape rejection vs in-pack symlink
        outside_f = tmp / "secret.txt"
        outside_f.write_text("top-secret", encoding="utf-8")
        esc_link = good / "escape.txt"
        in_link = good / "alias.json"
        blob_raw = good / "blob_noext"
        blob_raw.write_text("export const ok = 1;\n", encoding="utf-8")
        js_link = good / "alias.js"
        has_symlink = False
        try:
            os.symlink(outside_f, esc_link)
            os.symlink(good / "figure.json", in_link)
            os.symlink(blob_raw, js_link)
            has_symlink = True
        except OSError:
            has_symlink = False
        if has_symlink:
            rec("symlink_escape_rejected", pack_file(good, "escape.txt") is None and pack_file(good, "alias.json") is not None)

        # Live loopback HTTP server checks
        srv, _, meta = start_background_server(good, port=0)
        try:
            p = meta["port"]
            st, hdr, _ = _http_get(p, "/figure-frame?pack=demo-pet")
            csp = hdr.get("content-security-policy", "")
            rec("frame_csp_connect_own", st == 200 and f"connect-src http://127.0.0.1:{p}/packs/demo-pet/" in csp, csp)
            st2, hdr2, _ = _http_get(p, "/packs/demo-pet/figure.json", {"Origin": "null"})
            rec("pack_cors_null", st2 == 200 and hdr2.get("access-control-allow-origin") == "null")
            st3, _, _ = _http_get(p, "/packs/demo-pet/../soft/figure.json")
            rec("pack_traversal_404", st3 == 404, f"status={st3}")
            st4, _, body4 = _http_get(p, "/api/figures")
            api_ok = st4 == 200 and json.loads(body4.decode("utf-8"))[0]["id"] == "demo-pet"
            rec("api_figures_ok", api_ok)
            if has_symlink:
                st_esc, _, _ = _http_get(p, "/packs/demo-pet/escape.txt")
                st_in, _, _ = _http_get(p, "/packs/demo-pet/alias.json")
                st_js, hdr_js, _ = _http_get(p, "/packs/demo-pet/alias.js")
                ct_js = hdr_js.get("content-type", "")
                ok_sym = st_esc == 404 and st_in == 200 and st_js == 200 and "javascript" in ct_js
                rec("http_symlink_guard", ok_sym, f"esc={st_esc},in={st_in},js={st_js}:{ct_js}")
            st5, _, body5 = _http_get(p, "/api/figures/status")
            rec("api_status_ok", st5 == 200 and "problems" in json.loads(body5.decode("utf-8")))
        finally:
            srv.shutdown()
            srv.server_close()

        # PNG audit + diff + contact sheet
        a = bytearray([20, 24, 32, 255] * (32 * 24))
        b = bytearray(a)
        for y in range(6, 18):
            for x in range(8, 20):
                i = (y * 32 + x) * 4
                b[i], b[i + 1], b[i + 2], b[i + 3] = 240, 120, 80, 255
        raw_b = encode_png_rgba(32, 24, b)
        dw, dh, drgba = decode_png_rgba(raw_b)
        aud = audit_frame_pixels(dw, dh, drgba, bg_rgb=(20, 24, 32))
        df = diff_frames(32, 24, a, drgba)
        sheet = tmp / "sheet.png"
        sw, sh = build_contact_sheet([{"w": 32, "h": 24, "rgba": drgba, "label": "1:test"}], sheet, cols=1, cell_w=64, cell_h=48)
        rec("png_codec_audit_sheet", aud["fgPixels"] == 144 and df["changedPx"] == 144 and sheet.is_file() and sw > 64 and sh > 48)

        # Multi-axis alt_scheme fallback (2nd axis)
        alt2 = _pick_alt_scheme({
            "presets": [],
            "axes": [
                {"id": "base", "options": [{"id": "std"}]},
                {"id": "coat", "options": [{"id": "blue"}, {"id": "pink"}]},
            ],
        })
        rec("alt_scheme_second_axis", alt2 == "std-pink", str(alt2))

        # Adjacent changedPx vs diffFromIdlePx (A -> B -> A)
        shots_aba = [{"rgba": a}, {"rgba": drgba}]
        m_aba = _step_diff_metrics(32, 24, a, shots_aba)
        rec("adjacent_diff_aba", m_aba["changedPx"] == 144 and m_aba["diffFromIdlePx"] == 0, str(m_aba))

        # Capture error overwrites stale PASS report.json
        err_out = tmp / "err_out"
        err_out.mkdir(parents=True, exist_ok=True)
        (err_out / "report.json").write_text(json.dumps({"verdict": "PASS"}), encoding="utf-8")
        fake_bin = tmp / "fake_chrome.sh"
        fake_bin.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        os.chmod(fake_bin, 0o755)
        rep_err = run_capture(good, err_out, browser=str(fake_bin))
        disk_rep = json.loads((err_out / "report.json").read_text(encoding="utf-8"))
        ok_ov = rep_err["verdict"] == "BROWSER_UNAVAILABLE" and disk_rep["verdict"] != "PASS"
        rec("capture_err_overwrites_report", ok_ov, disk_rep.get("verdict", ""))

    passed = sum(1 for _, ok, _ in checks if ok)
    lines = [f"[{'PASS' if ok else 'FAIL'}] {n} {d}".strip() for n, ok, d in checks]
    lines.append(f"Self-test summary: {passed}/{len(checks)} passed")
    return passed == len(checks), lines
