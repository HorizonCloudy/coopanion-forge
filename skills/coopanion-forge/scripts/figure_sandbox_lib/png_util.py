"""Pure-stdlib PNG codec, pixel audit, frame diff, and contact sheet builder."""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

PNG_SIG = b"\x89PNG\r\n\x1a\n"

FONT_3X5: dict[str, tuple[str, ...]] = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "001", "010", "010"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "A": ("010", "101", "111", "101", "101"),
    "B": ("110", "101", "110", "101", "110"),
    "C": ("111", "100", "100", "100", "111"),
    "D": ("110", "101", "101", "101", "110"),
    "E": ("111", "100", "110", "100", "111"),
    "F": ("111", "100", "110", "100", "100"),
    "G": ("111", "100", "101", "101", "111"),
    "H": ("101", "101", "111", "101", "101"),
    "I": ("111", "010", "010", "010", "111"),
    "J": ("001", "001", "001", "101", "111"),
    "K": ("101", "101", "110", "101", "101"),
    "L": ("100", "100", "100", "100", "111"),
    "M": ("101", "111", "111", "101", "101"),
    "N": ("111", "101", "101", "101", "101"),
    "O": ("111", "101", "101", "101", "111"),
    "P": ("111", "101", "111", "100", "100"),
    "Q": ("111", "101", "101", "111", "001"),
    "R": ("110", "101", "110", "101", "101"),
    "S": ("111", "100", "111", "001", "111"),
    "T": ("111", "010", "010", "010", "010"),
    "U": ("101", "101", "101", "101", "111"),
    "V": ("101", "101", "101", "101", "010"),
    "W": ("101", "101", "111", "111", "101"),
    "X": ("101", "101", "010", "101", "101"),
    "Y": ("101", "101", "010", "010", "010"),
    "Z": ("111", "001", "010", "100", "111"),
    "-": ("000", "000", "111", "000", "000"),
    "+": ("000", "010", "111", "010", "000"),
    ":": ("000", "010", "000", "010", "000"),
    ".": ("000", "000", "000", "000", "010"),
    "_": ("000", "000", "000", "000", "111"),
    "/": ("001", "001", "010", "100", "100"),
    "(": ("010", "100", "100", "100", "010"),
    ")": ("010", "001", "001", "001", "010"),
    "%": ("101", "001", "010", "100", "101"),
    "#": ("101", "111", "101", "111", "101"),
    "=": ("000", "111", "000", "111", "000"),
    " ": ("000", "000", "000", "000", "000"),
}


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def decode_png_rgba(raw: bytes) -> tuple[int, int, bytearray]:
    if not raw.startswith(PNG_SIG):
        raise ValueError("Invalid PNG signature")
    pos = 8
    w = h = bit_depth = color_type = 0
    idat = bytearray()
    while pos + 8 <= len(raw):
        ln, ctype = struct.unpack(">I4s", raw[pos : pos + 8])
        data = raw[pos + 8 : pos + 8 + ln]
        pos += 12 + ln
        if ctype == b"IHDR":
            w, h, bit_depth, color_type, comp, filt, interlace = struct.unpack(">IIBBBBB", data)
            if bit_depth != 8 or comp != 0 or filt != 0 or interlace != 0:
                raise ValueError(f"Unsupported PNG format: bd={bit_depth} interlace={interlace}")
            if color_type not in (2, 6):
                raise ValueError(f"Unsupported PNG color_type={color_type}")
        elif ctype == b"IDAT":
            idat.extend(data)
        elif ctype == b"IEND":
            break
    bpp = 4 if color_type == 6 else 3
    stride = w * bpp
    decomp = zlib.decompress(bytes(idat))
    prev = bytearray(stride)
    out = bytearray(w * h * 4)
    idx = 0
    for y in range(h):
        ft = decomp[idx]
        idx += 1
        row = bytearray(decomp[idx : idx + stride])
        idx += stride
        if ft == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ft == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif ft == 3:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ft == 4:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                up_left = prev[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth(left, prev[i], up_left)) & 0xFF
        prev = row
        dst = y * w * 4
        if bpp == 4:
            out[dst : dst + w * 4] = row
        else:
            for x in range(w):
                s = x * 3
                d = dst + x * 4
                out[d] = row[s]
                out[d + 1] = row[s + 1]
                out[d + 2] = row[s + 2]
                out[d + 3] = 255
    return w, h, out


def _chunk(ctype: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


def encode_png_rgba(w: int, h: int, rgba: bytes | bytearray) -> bytes:
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    stride = w * 4
    raw = bytearray((stride + 1) * h)
    for y in range(h):
        off = y * (stride + 1)
        raw[off] = 0
        raw[off + 1 : off + 1 + stride] = rgba[y * stride : (y + 1) * stride]
    idat = zlib.compress(bytes(raw), level=6)
    return PNG_SIG + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def audit_frame_pixels(
    w: int, h: int, rgba: bytes | bytearray, bg_rgb: tuple[int, int, int] | None = None,
    roi: tuple[int, int, int, int] | None = None,
) -> dict[str, int | float | list[int]]:
    x0, y0, x1, y1 = roi if roi else (0, 0, w, h)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    if bg_rgb is None:
        sx = min(w - 1, x0 + 4)
        sy = min(h - 1, y0 + 4)
        idx0 = (sy * w + sx) * 4
        bg_rgb = (rgba[idx0], rgba[idx0 + 1], rgba[idx0 + 2])
    br, bg, bb = bg_rgb
    fg = 0
    total = max(1, (x1 - x0) * (y1 - y0))
    min_x, min_y, max_x, max_y = x1, y1, -1, -1
    for y in range(y0, y1):
        row = y * w * 4
        for x in range(x0, x1):
            i = row + x * 4
            if abs(rgba[i] - br) + abs(rgba[i + 1] - bg) + abs(rgba[i + 2] - bb) > 18:
                fg += 1
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
    bbox = [min_x, min_y, max_x + 1, max_y + 1] if max_x >= min_x else [0, 0, 0, 0]
    return {
        "fgPixels": fg,
        "fgRatio": round(fg / total, 5),
        "bgRgb": [br, bg, bb],
        "bbox": bbox,
    }


def diff_frames(
    w: int, h: int, a: bytes | bytearray, b: bytes | bytearray,
    roi: tuple[int, int, int, int] | None = None, thresh: int = 18,
) -> dict[str, int | float]:
    x0, y0, x1, y1 = roi if roi else (0, 0, w, h)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    changed = 0
    total = max(1, (x1 - x0) * (y1 - y0))
    for y in range(y0, y1):
        row = y * w * 4
        for x in range(x0, x1):
            i = row + x * 4
            if abs(a[i] - b[i]) + abs(a[i + 1] - b[i + 1]) + abs(a[i + 2] - b[i + 2]) > thresh:
                changed += 1
    return {"changedPx": changed, "changedRatio": round(changed / total, 5)}


def _draw_text(buf: bytearray, bw: int, bh: int, x: int, y: int, txt: str, rgb: tuple[int, int, int], sc: int = 2) -> None:
    cx = x
    for ch in txt.upper():
        glyph = FONT_3X5.get(ch, FONT_3X5[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit != "1":
                    continue
                for sy in range(sc):
                    py = y + gy * sc + sy
                    if py < 0 or py >= bh:
                        continue
                    for sx in range(sc):
                        px = cx + gx * sc + sx
                        if 0 <= px < bw:
                            i = (py * bw + px) * 4
                            buf[i], buf[i + 1], buf[i + 2], buf[i + 3] = rgb[0], rgb[1], rgb[2], 255
        cx += 4 * sc


def build_contact_sheet(
    frames: list[dict[str, object]], out_path: Path, title: str = "FIGURE SANDBOX",
    cols: int = 4, cell_w: int = 320, cell_h: int = 240,
) -> tuple[int, int]:
    n = max(1, len(frames))
    cols = max(1, min(cols, n))
    rows = (n + cols - 1) // cols
    pad, hdr, cap = 12, 34, 24
    out_w = pad + cols * (cell_w + pad)
    out_h = hdr + pad + rows * (cell_h + cap + pad)
    buf = bytearray(out_w * out_h * 4)
    for i in range(0, len(buf), 4):
        buf[i], buf[i + 1], buf[i + 2], buf[i + 3] = 18, 22, 30, 255
    _draw_text(buf, out_w, out_h, pad, 10, title[:70], (235, 242, 255), 2)
    for idx, item in enumerate(frames):
        r, c = divmod(idx, cols)
        ox = pad + c * (cell_w + pad)
        oy = hdr + pad + r * (cell_h + cap + pad)
        fw, fh, frgba = int(item["w"]), int(item["h"]), item["rgba"]
        for dy in range(cell_h):
            sy = min(fh - 1, (dy * fh) // cell_h)
            dst_row = (oy + dy) * out_w * 4
            src_row = sy * fw * 4
            for dx in range(cell_w):
                sx = min(fw - 1, (dx * fw) // cell_w)
                di, si = dst_row + (ox + dx) * 4, src_row + sx * 4
                buf[di : di + 4] = frgba[si : si + 4]
        label = str(item.get("label", f"#{idx + 1}"))[:36]
        _draw_text(buf, out_w, out_h, ox + 2, oy + cell_h + 6, label, (170, 225, 195), 2)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(encode_png_rgba(out_w, out_h, buf))
    return out_w, out_h
