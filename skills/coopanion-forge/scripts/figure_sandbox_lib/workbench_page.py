"""Workbench HTML/CSS shell for live monitoring and scripted capture."""
from __future__ import annotations

WORKBENCH_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Coopanion Figure Sandbox Workbench</title>
<style>
* { box-sizing: border-box; }
body {
  margin: 0; font: 13px/1.4 system-ui, sans-serif;
  background: #141821; color: #e6ecf5; display: flex; height: 100vh; overflow: hidden;
}
#stage-wrap {
  position: relative; flex: 1; display: flex; align-items: center; justify-content: center;
  background: #1a202c; overflow: hidden;
}
#stage-wrap.bg-light { background: #eef2f7; color: #1b2430; }
#stage-wrap.bg-grid {
  background-image: linear-gradient(rgba(140,160,190,0.14) 1px, transparent 1px),
    linear-gradient(90deg, rgba(140,160,190,0.14) 1px, transparent 1px);
  background-size: 32px 32px;
}
#stage {
  position: relative; width: 640px; height: 480px;
  border: 1px solid #3c4a63; overflow: hidden; user-select: none;
}
#fig-frame {
  position: absolute; inset: 0; width: 100%; height: 100%;
  border: 0; pointer-events: none; background: transparent;
}
#overlay {
  position: absolute; inset: 0; width: 100%; height: 100%;
  pointer-events: auto; cursor: grab;
}
#panel {
  width: 340px; background: #10141c; border-left: 1px solid #2b3447;
  padding: 10px; overflow-y: auto; display: flex; flex-direction: column; gap: 8px;
}
.sec { border: 1px solid #263044; border-radius: 6px; padding: 8px; background: #161c28; }
.sec h4 { margin: 0 0 6px; font-size: 12px; color: #9bb4d8; text-transform: uppercase; }
.row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
button, select {
  background: #232d40; color: #e6ecf5; border: 1px solid #3a4a66;
  border-radius: 4px; padding: 4px 7px; font-size: 12px; cursor: pointer;
}
button:hover { background: #2f3c55; }
.badge { padding: 2px 6px; border-radius: 4px; font-weight: 600; font-size: 11px; }
.ok { background: #1f5c3a; color: #b9f6ca; }
.err { background: #7a232b; color: #ffcdd2; }
.warn { background: #6b5219; color: #ffe082; }
#log {
  height: 120px; overflow-y: auto; font: 11px/1.35 ui-monospace, monospace;
  background: #0b0e14; padding: 6px; border-radius: 4px; white-space: pre-wrap;
}
</style>
</head>
<body>
<div id="stage-wrap" class="bg-grid">
  <div id="stage">
    <iframe id="fig-frame" sandbox="allow-scripts"></iframe>
    <canvas id="overlay" width="640" height="480"></canvas>
  </div>
</div>
<aside id="panel">
  <div class="sec">
    <h4>Status &amp; View</h4>
    <div class="row">
      <span id="st-badge" class="badge warn">LOADING</span>
      <span id="st-meta"></span>
    </div>
    <div class="row" style="margin-top:6px">
      <button id="btn-bg">BG:Dark</button>
      <label><input id="chk-grid" type="checkbox" checked>Grid</label>
      <label><input id="chk-ov" type="checkbox" checked>Overlay</label>
      <label><input id="chk-win" type="checkbox">Windows</label>
    </div>
  </div>
  <div class="sec">
    <h4>Presets &amp; Axes</h4>
    <div id="presets-box" class="row"></div>
    <div id="axes-box" class="row" style="margin-top:6px"></div>
  </div>
  <div class="sec">
    <h4>Vocab (Expressions / Motions)</h4>
    <div id="vocab-expr" class="row"></div>
    <div id="vocab-mot" class="row" style="margin-top:6px"></div>
  </div>
  <div class="sec">
    <h4>Walk / Moves / Runtime</h4>
    <div class="row">
      <button id="btn-w-l">Walk L</button>
      <button id="btn-w-r">Walk R</button>
      <button id="btn-talk">Talk</button>
      <button id="btn-nodraw">step(dt,false)</button>
    </div>
    <div id="moves-box" class="row" style="margin-top:6px"></div>
  </div>
  <div class="sec">
    <h4>Telemetry Log</h4>
    <div id="log"></div>
  </div>
</aside>
<script type="module" src="/web/workbench.js"></script>
</body>
</html>
"""
