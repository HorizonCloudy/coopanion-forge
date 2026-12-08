"""Coopanion v0.2.28 packs.ts 1:1 static manifest & path validator."""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
from typing import Any

MANIFEST_FILE = "figure.json"
MANIFEST_VERSION = 2
FIGURE_API = 2
MANIFEST_OLDEST = 2
FIGURE_API_OLDEST = 2
COO = "coo"
INLINE_TAG_MAX = 32
PACK_SOUND_KINDS = ("move", "touch", "face", "snore", "talk")
PACK_SOUND_REPEATS = ("overlap", "restart", "finish")
PACK_NEEDS = ("windows",)
VOICE_PITCH = (0.5, 2.0)
EFFECTS_REACH_MAX = 2.0
MOVES_MAX = 8
MOVE_PARAMS_MAX = 2
DEFAULT_TARGETS = ("left", "center", "right", "cursor")
AUDIO_EXTS = {".ogg", ".mp3", ".wav"}
WORD_KINDS = {"expression", "motion"}

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
OPTION_ID_RE = re.compile(r"^[a-z0-9]{1,24}$")
PART_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
SOUND_NAME_RE = re.compile(r"^[a-z][a-zA-Z0-9-]{0,31}$")
PARAM_ID_RE = re.compile(r"^[a-z][a-zA-Z0-9]{0,23}$")
HEX_RE = re.compile(r"^#(?:[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})$", re.I)
NAME_BREAK_RE = re.compile(r"[,，、\s【】<>＜＞]")
SCHEME_RE = re.compile(r"^[a-z]+:", re.I)
BAD_CHARS_RE = re.compile(r'[<>"\x00-\x1f]')


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def inside(p: Any) -> bool:
    if not isinstance(p, str) or not p or p.startswith("/"):
        return False
    if ".." in re.split(r"[\\/]", p):
        return False
    if SCHEME_RE.match(p) or BAD_CHARS_RE.search(p):
        return False
    return True


def pack_file(pack_dir: Path, rel: str) -> Path | None:
    if not inside(rel):
        return None
    root = Path(os.path.realpath(pack_dir))
    cand = Path(os.path.realpath(root / rel))
    if cand == root or not cand.is_relative_to(root):
        return None
    return cand


def names_of(v: Any) -> dict[str, str] | None:
    if not isinstance(v, dict):
        return None
    out = {k: s.strip() for k, s in v.items() if isinstance(k, str) and isinstance(s, str) and s.strip()}
    return out or None


def bubble_of(raw: Any) -> dict[str, dict[str, str]] | None:
    if not isinstance(raw, dict):
        return None
    out: dict[str, dict[str, str]] = {}
    for mode in ("light", "dark"):
        c = raw.get(mode)
        if not isinstance(c, dict):
            return None
        if not all(isinstance(c.get(k), str) and HEX_RE.match(c[k]) for k in ("fill", "text", "line")):
            return None
        out[mode] = {"fill": c["fill"], "text": c["text"], "line": c["line"]}
    return out


def within(v: Any, lo: float, hi: float, fallback: float) -> float:
    return float(v) if _is_num(v) and lo <= float(v) <= hi else float(fallback)


def _read_vocab(raw: Any, skipped: list[str]) -> list[dict[str, Any]] | str:
    if not isinstance(raw, list):
        return "vocabNotArray: vocab must be an array"
    out: list[dict[str, Any]] = []
    taken: set[str] = set()
    for w in raw:
        if not isinstance(w, dict):
            return "badWordId: vocab entry must be object"
        wid = w.get("id")
        if not isinstance(wid, str) or not ID_RE.match(wid):
            return f"badWordId: {wid!r}"
        kind = w.get("kind")
        if not isinstance(kind, str) or kind not in WORD_KINDS:
            skipped.append(f"unknownKind: {wid} ({kind!r})")
            continue
        raw_names = w.get("names") if w.get("names") is not None else {}
        if not isinstance(raw_names, dict):
            return f"namesNotArray: {wid}"
        names: dict[str, list[str]] = {}
        for lang, lst in raw_names.items():
            if not isinstance(lst, list):
                return f"namesNotArray: {wid}.{lang}"
            for n in lst:
                if (
                    not isinstance(n, str)
                    or not n.strip()
                    or len(n) > INLINE_TAG_MAX
                    or NAME_BREAK_RE.search(n)
                ):
                    return f"badWordName: {wid} ({n!r})"
            names[lang] = list(lst)
        for token in [wid, *[x for v in names.values() for x in v]]:
            if token in taken:
                return f"nameTaken: {token}"
            taken.add(token)
        about = names_of(w.get("about"))
        if not about:
            return f"noWordAbout: {wid}"
        sec = w.get("seconds")
        if not _is_num(sec) or float(sec) <= 0:
            return f"badSeconds: {wid}"
        item: dict[str, Any] = {
            "id": wid,
            "kind": kind,
            "names": names,
            "about": about,
            "seconds": float(sec),
        }
        if w.get("lasting") is True:
            item["lasting"] = True
        out.append(item)
    return out


def _read_sounds(raw: Any, pack_dir: Path, skipped: list[str]) -> dict[str, Any] | str:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        return "soundsNotObject: sounds must be an object"
    out: dict[str, Any] = {}
    for name, d in raw.items():
        if not isinstance(name, str) or not SOUND_NAME_RE.match(name):
            return f"badSoundName: {name!r}"
        if not isinstance(d, dict) or not inside(d.get("file")):
            return f"badSoundFile: {name}"
        vol = d.get("volume", 1.0)
        if not _is_num(vol) or not (0.0 <= float(vol) <= 1.0):
            return f"badVolume: {name}"
        rel = d["file"]
        if Path(rel).suffix.lower() not in AUDIO_EXTS:
            skipped.append(f"soundType: {name} ({rel})")
            continue
        skind = d.get("kind")
        if not isinstance(skind, str) or skind not in PACK_SOUND_KINDS:
            skipped.append(f"soundKind: {name} ({skind!r})")
            continue
        fp = pack_file(pack_dir, rel)
        if fp is None or not fp.is_file():
            skipped.append(f"soundMissing: {name} ({rel})")
            continue
        entry: dict[str, Any] = {"file": rel, "kind": skind, "volume": float(vol)}
        if "repeat" in d:
            rep = d["repeat"]
            if skind == "talk" or not isinstance(rep, str) or rep not in PACK_SOUND_REPEATS:
                skipped.append(f"soundRepeat: {name} ({rep!r})")
            else:
                entry["repeat"] = rep
        out[name] = entry
    return out


def _read_moves(raw: Any) -> list[dict[str, Any]] | str:
    if raw is None:
        return []
    if not isinstance(raw, list):
        return "movesNotArray: moves must be an array"
    if len(raw) > MOVES_MAX:
        return f"tooManyMoves: max {MOVES_MAX}"
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for m in raw:
        if not isinstance(m, dict):
            return "badMoveId: move entry must be object"
        mid = m.get("id")
        is_num_id = False
        if isinstance(mid, str) and mid.strip():
            try:
                is_num_id = math.isfinite(float(mid))
            except ValueError:
                is_num_id = False
        if not isinstance(mid, str) or not ID_RE.match(mid) or mid in DEFAULT_TARGETS or is_num_id:
            return f"badMoveId: {mid!r}"
        if mid in seen:
            return f"moveTaken: {mid}"
        seen.add(mid)
        mname, mabout = names_of(m.get("name")), names_of(m.get("about"))
        if not mname or not mabout:
            return f"noMoveText: {mid}"
        plist = m.get("params") if m.get("params") is not None else []
        if not isinstance(plist, list) or len(plist) > MOVE_PARAMS_MAX:
            return f"badMoveParams: {mid}"
        params: list[dict[str, Any]] = []
        pseen: set[str] = set()
        for p in plist:
            if not isinstance(p, dict):
                return f"badMoveParams: {mid}"
            pid = p.get("id")
            pa = names_of(p.get("about"))
            pmin, pmax = p.get("min"), p.get("max")
            if (
                not isinstance(pid, str)
                or not PARAM_ID_RE.match(pid)
                or pid in pseen
                or not pa
                or not _is_num(pmin)
                or not _is_num(pmax)
                or not (float(pmin) < float(pmax))
            ):
                return f"badMoveParams: {mid}"
            pseen.add(pid)
            params.append({"id": pid, "about": pa, "min": float(pmin), "max": float(pmax)})
        out.append({"id": mid, "name": mname, "about": mabout, "params": params})
    return out


def _read_parts(raw: Any) -> list[dict[str, Any]] | str:
    if raw is None:
        return []
    if not isinstance(raw, list):
        return "partsNotArray: parts must be an array"
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for p in raw:
        if not isinstance(p, dict):
            return "badPart: part entry must be object"
        pid = p.get("id")
        pn = names_of(p.get("name"))
        if not isinstance(pid, str) or not PART_ID_RE.match(pid) or pid in seen or not pn:
            return f"badPart: {pid!r}"
        seen.add(pid)
        out.append({"id": pid, "name": pn})
    return out


def _read_needs(raw: Any, skipped: list[str]) -> list[str] | str:
    if raw is None:
        return []
    if not isinstance(raw, list):
        return "needsNotArray: needs must be an array"
    out: list[str] = []
    for n in raw:
        if isinstance(n, str) and n in PACK_NEEDS:
            if n not in out:
                out.append(n)
        else:
            skipped.append(f"unknownNeed: {n!r}")
    return out


def read_manifest(pack_dir: Path, builtin: bool = False) -> tuple[dict[str, Any] | None, str | None, list[str]]:
    skipped: list[str] = []
    mf = pack_dir / MANIFEST_FILE
    if not mf.is_file():
        return None, f"noManifest: missing {MANIFEST_FILE}", skipped
    try:
        raw = json.loads(mf.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, f"badJson: {exc}", skipped
    if not isinstance(raw, dict):
        return None, "badJson: root must be object", skipped
    for key, lo, hi in (("manifest", MANIFEST_OLDEST, MANIFEST_VERSION), ("api", FIGURE_API_OLDEST, FIGURE_API)):
        val = raw.get(key)
        if not _is_int(val):
            return None, f"notInteger: {key}={val!r}", skipped
        if val > hi:
            return None, f"tooNew: {key}={val} > {hi}", skipped
        if val < lo:
            return None, f"tooOld: {key}={val} < {lo}", skipped
    pid = raw.get("id")
    if not isinstance(pid, str) or not ID_RE.match(pid) or (pid == COO and not builtin):
        return None, f"badId: {pid!r}", skipped
    name, about = names_of(raw.get("name")), names_of(raw.get("about"))
    if not name:
        return None, "noName: name must be non-empty localized map", skipped
    if not about:
        return None, "noAbout: about must be non-empty localized map", skipped
    entry, exp = raw.get("entry"), raw.get("export")
    if not inside(entry) or not isinstance(exp, str) or not exp:
        return None, "badEntry: invalid entry path or export name", skipped
    if raw.get("model") is not None and not inside(raw.get("model")):
        return None, "badModel: model path outside pack", skipped
    if raw.get("thumb") is not None and not inside(raw.get("thumb")):
        return None, "badThumb: thumb path outside pack", skipped
    axes: list[dict[str, Any]] = []
    for ax in raw.get("axes") if isinstance(raw.get("axes"), list) else []:
        an = names_of(ax.get("name")) if isinstance(ax, dict) else None
        opts_raw = ax.get("options") if isinstance(ax, dict) else None
        aid = ax.get("id") if isinstance(ax, dict) else None
        if not isinstance(aid, str) or not ID_RE.match(aid) or not an or not isinstance(opts_raw, list) or not opts_raw:
            return None, f"badAxis: {aid!r}", skipped
        opts: list[dict[str, Any]] = []
        for opt in opts_raw:
            oid = opt.get("id") if isinstance(opt, dict) else None
            on = names_of(opt.get("name")) if isinstance(opt, dict) else None
            oth = opt.get("thumb") if isinstance(opt, dict) else None
            if not isinstance(oid, str) or not OPTION_ID_RE.match(oid) or not on or (oth is not None and not inside(oth)):
                return None, f"badOption: {aid}.{oid!r}", skipped
            item: dict[str, Any] = {"id": oid, "name": on}
            if oth:
                item["thumb"] = oth
            if isinstance(opt.get("accent"), str):
                item["accent"] = opt["accent"]
            opts.append(item)
        axes.append({"id": aid, "name": an, "options": opts})
    presets: list[dict[str, Any]] = []
    for pr in raw.get("presets") if isinstance(raw.get("presets"), list) else []:
        pr_id = pr.get("id") if isinstance(pr, dict) else None
        pick = pr.get("pick") if isinstance(pr, dict) else None
        if not isinstance(pr_id, str) or not ID_RE.match(pr_id) or not isinstance(pick, dict):
            return None, f"badPreset: {pr_id!r}", skipped
        for ax in axes:
            if not any(o["id"] == pick.get(ax["id"]) for o in ax["options"]):
                return None, f"presetMissing: {pr_id}.{ax['id']}", skipped
        pobj: dict[str, Any] = {"id": pr_id, "pick": {ax["id"]: str(pick[ax["id"]]) for ax in axes}}
        if names_of(pr.get("name")):
            pobj["name"] = names_of(pr.get("name"))
        if isinstance(pr.get("accent"), str):
            pobj["accent"] = pr["accent"]
        if isinstance(pr.get("console"), dict):
            pobj["console"] = pr["console"]
        if bubble_of(pr.get("bubble")):
            pobj["bubble"] = bubble_of(pr.get("bubble"))
        presets.append(pobj)
    vocab = _read_vocab(raw.get("vocab"), skipped)
    if isinstance(vocab, str):
        return None, vocab, skipped
    parts = _read_parts(raw.get("parts"))
    if isinstance(parts, str):
        return None, parts, skipped
    sounds = _read_sounds(raw.get("sounds"), pack_dir, skipped)
    if isinstance(sounds, str):
        return None, sounds, skipped
    can_raw = raw.get("can") if isinstance(raw.get("can"), dict) else {}
    walk_v = can_raw.get("walk")
    if walk_v is not None and not isinstance(walk_v, bool):
        skipped.append(f"badWalk: {walk_v!r}")
    moves = _read_moves(raw.get("moves"))
    if isinstance(moves, str):
        return None, moves, skipped
    needs = _read_needs(raw.get("needs"), skipped)
    if isinstance(needs, str):
        return None, needs, skipped
    voice_raw = raw.get("voice") if isinstance(raw.get("voice"), dict) else {}
    eff_raw = raw.get("effects") if isinstance(raw.get("effects"), dict) else {}
    out: dict[str, Any] = {
        "manifest": MANIFEST_VERSION, "api": raw["api"], "id": pid,
        "version": raw["version"] if isinstance(raw.get("version"), str) else "0.0.0",
        "name": name, "about": about, "entry": entry, "export": exp,
        "axes": axes, "presets": presets, "vocab": vocab, "parts": parts,
        "sounds": sounds, "can": {"walk": walk_v is not False}, "moves": moves, "needs": needs,
        "voice": {"pitch": within(voice_raw.get("pitch"), VOICE_PITCH[0], VOICE_PITCH[1], 1.0)},
        "effects": {"reach": within(eff_raw.get("reach"), 0.0, EFFECTS_REACH_MAX, 0.0)},
    }
    if bubble_of(raw.get("bubble")):
        out["bubble"] = bubble_of(raw.get("bubble"))
    for opt_k in ("author", "license", "model", "thumb"):
        if isinstance(raw.get(opt_k), str) and raw[opt_k]:
            out[opt_k] = raw[opt_k]
    if isinstance(raw.get("credits"), list):
        out["credits"] = raw["credits"]
    return out, None, skipped


def validate_pack(pack_dir: str | Path, builtin: bool = False) -> dict[str, Any]:
    root = Path(pack_dir).resolve()
    manifest, err, skipped = read_manifest(root, builtin=builtin)
    if err is not None or manifest is None:
        return {"ok": False, "dir": str(root), "error": err, "skipped": skipped, "warnings": [], "manifest": None}
    warnings: list[str] = []
    for key in ("entry", "model", "thumb"):
        rel = manifest.get(key)
        if rel:
            fp = pack_file(root, rel)
            if fp is None or not fp.is_file():
                if key == "entry":
                    return {
                        "ok": False, "dir": str(root), "error": f"missingFile: {rel}",
                        "skipped": skipped, "warnings": warnings, "manifest": None,
                    }
                warnings.append(f"missingOptionalFile: {key}={rel}")
    return {"ok": True, "dir": str(root), "error": None, "skipped": skipped, "warnings": warnings, "manifest": manifest}
