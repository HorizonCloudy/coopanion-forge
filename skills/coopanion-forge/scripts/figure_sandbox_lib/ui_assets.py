"""Aggregated sandbox web assets (figure-frame, builtin kit shim, workbench)."""
from __future__ import annotations

from .frame_assets import FIGURE_FRAME_HTML, FIGURE_FRAME_JS
from .kit_shim import KIT_BODY_JS, KIT_RIG_JS
from .workbench_page import WORKBENCH_HTML
from .workbench_script import WORKBENCH_JS_PART1
from .workbench_script_p2 import WORKBENCH_JS_PART2
from .workbench_script_p3 import WORKBENCH_JS_PART3

WORKBENCH_JS = WORKBENCH_JS_PART1 + WORKBENCH_JS_PART2 + WORKBENCH_JS_PART3

BUILTIN_WEB_FILES: dict[str, tuple[str, str]] = {
    "figure-frame.html": ("text/html; charset=utf-8", FIGURE_FRAME_HTML),
    "figure-frame.js": ("application/javascript; charset=utf-8", FIGURE_FRAME_JS),
    "kit/body.js": ("application/javascript; charset=utf-8", KIT_BODY_JS),
    "kit/rig.js": ("application/javascript; charset=utf-8", KIT_RIG_JS),
    "workbench.html": ("text/html; charset=utf-8", WORKBENCH_HTML),
    "workbench.js": ("application/javascript; charset=utf-8", WORKBENCH_JS),
}
