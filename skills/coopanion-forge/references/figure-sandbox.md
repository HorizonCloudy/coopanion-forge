# 形象包本地沙箱与无头帧抓取（figure_sandbox.py）

零第三方依赖（Python 3.11+ 标准库，兼容 `python3 -I`），用于 Coopanion 形象包交付前的静态契约校验、实时监看交互测试与无头真渲染抓取。

## 命令速查

```bash
# 1. 静态契约校验（对齐 Coopanion v0.2.28 packs.ts）
python3 -I skills/coopanion-forge/scripts/figure_sandbox.py validate <pack-dir> [--builtin]

# 2. 启动 127.0.0.1 实时监看与交互工作台（支持接入真宿主 web/）
python3 -I skills/coopanion-forge/scripts/figure_sandbox.py serve <pack-dir> \
  [--port 0] [--builtin] [--host-web <desktop-pet-web-dir>] [--strict-csp-legacy]

# 3. 无头 CDP 真渲染剧本抓取（产出 report.json / contact_sheet.png / telemetry.csv）
python3 -I skills/coopanion-forge/scripts/figure_sandbox.py capture <pack-dir> \
  --out <out-dir> [--builtin] [--host-web <desktop-pet-web-dir>] [--browser <bin>]

# 4. 零浏览器 CI 自检
python3 -I skills/coopanion-forge/scripts/figure_sandbox.py --self-test
```

## 校验与沙箱边界

- **静态校验 (`validate`)**：核对 `manifest=2` / `api=2`、`ID` / `OPTION_ID` / `PART_ID` / `SOUND_NAME` / `PARAM_ID` / `HEX` / `NAME_BREAK`、`inside()` 与 `packFile` 防目录穿越、以及 `axes/presets/vocab/parts/sounds/moves/needs/can/voice/effects/bubble` 全硬拒与 `skipped` 软跳过。
- **沙箱服务 (`serve`)**：仅绑 `127.0.0.1`；`/figure-frame?pack=<id>` 复刻宿主 CSP（安装包 `connect-src` 仅限 `/packs/<id>/`，`--strict-csp-legacy` 强制 `'none'`）；`/packs/<id>/...` 实施 `packFile` 防越界并按 `Origin: null` 返回 `Access-Control-Allow-Origin: null`；`/workbench` 提供深浅底、网格、地面线、`layout.box`/`hit`/`bubble`/`BOX_MAX` 叠加层、虚拟 `windows/ledges` 开关、presets/axes 换装、vocab/walk/moves 与 `TOUCH_MS=1000` 拖拽抛落测试。
- **无头抓取 (`capture`)**：隔离临时 Chrome profile（`finally` 自动清理），严守 `READY_MS=20000`；顺序执行待机、换装、表情/动作词、走路、拖拽抛落与 `step(dt, false)` 剧本；每步经 `Page.captureScreenshot` 穿透 sandbox iframe 采样前景像素与帧间变化 `changedPx`。未找到浏览器时落盘 `BROWSER_UNAVAILABLE` 并退出码 `2`（绝不假绿）。

## 证据边界

沙箱通过证明：manifest 合规、CSP/CORS 边界下 20s 内就绪、三必选方法（`step`/`layout`/`do`）无报错且产生真实像素变化。仍需在真宿主装扮页复核导入包大小提示与长期常驻表现。
