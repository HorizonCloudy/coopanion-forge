# 形象包本地沙箱与无头帧抓取（figure_sandbox.py）

零第三方依赖（Python 3.11+ 标准库，兼容 `python3 -I`），用于 Coopanion 形象包交付前的静态契约校验、实时监看交互测试与无头真渲染抓取。

## 命令速查

下文 `${FORGE_HOME}` 为本 skill 的安装目录（执行前替换为实际路径，或先 `export FORGE_HOME=<skill安装目录>`）。

```bash
# 1. 静态契约校验（对齐 Coopanion v0.2.28 packs.ts）
python3 -I "${FORGE_HOME}/scripts/figure_sandbox.py" validate <pack-dir> [--builtin]

# 2. 启动 127.0.0.1 实时监看与交互工作台（支持接入真宿主 web/）
python3 -I "${FORGE_HOME}/scripts/figure_sandbox.py" serve <pack-dir> \
  [--port 0] [--builtin] [--host-web <desktop-pet-web-dir>] [--strict-csp-legacy]

# 3. 无头 CDP 真渲染剧本抓取（产出 report.json / contact_sheet.png / telemetry.csv）
python3 -I "${FORGE_HOME}/scripts/figure_sandbox.py" capture <pack-dir> \
  --out <out-dir> [--builtin] [--host-web <desktop-pet-web-dir>] [--browser <bin>]

# 4. 零浏览器 CI 自检
python3 -I "${FORGE_HOME}/scripts/figure_sandbox.py" --self-test
```

## 校验与沙箱边界

- **静态校验 (`validate`)**：核对 `manifest=2` / `api=2`、`ID` / `OPTION_ID` / `PART_ID` / `SOUND_NAME` / `PARAM_ID` / `HEX` / `NAME_BREAK`、`inside()` 与 `pack_file()` 防目录穿越及符号链接逃逸。校验结果分三类：
  - **硬拒绝 (`ok=false`)**：缺必填项、非法 id/路径/数值或重复词名；
  - **软跳过与字段移除 (`skipped`)**：未知词类/依赖、无效 `can.walk`、缺失或扩展名/`kind` 不合规的声音整段跳过；声音文件与 `kind` 有效但 `repeat` 不合规（`repeat` 仅认 `overlap/restart/finish` 且 `talk` 永不收）时记 `soundRepeat` 并仅移除 `repeat` 字段、保留声音；
  - **静默默认值回退（不拒不记 `skipped`）**：`voice.pitch` 越界回退 `1.0`、`effects.reach` 越界回退 `0.0`、`version` 非字符串回退 `0.0.0`、不完整 `bubble` 静默丢弃。
- **沙箱服务 (`serve`)**：仅绑 `127.0.0.1`；`/figure-frame?pack=<id>` 复刻宿主 CSP（安装包 `connect-src` 仅限 `/packs/<id>/`，`--strict-csp-legacy` 强制 `'none'`）；`/packs/<id>/...` 实施解析后真实路径防越界并按 `Origin: null` 返回 `Access-Control-Allow-Origin: null`；`/workbench` 提供深浅底、网格、地面线、`layout.box`/`hit`/`bubble`/`BOX_MAX` 叠加层、虚拟 `windows/ledges` 开关、presets/axes 同步换装、vocab/walk/moves 与 `TOUCH_MS=1000` 拖拽抛落测试。
- **无头抓取 (`capture`)**：隔离临时 Chrome profile（`finally` 自动清理），严守 `READY_MS=20000`；按需执行待机、换装、表情/动作词、走路、拖拽抛落与 `step(dt, false)` 剧本；每步经 `Page.captureScreenshot` 穿透 sandbox iframe 采样前景像素、相邻帧变化 `changedPx` 及相对待机基准变化 `diffFromIdlePx`。沙箱服务启动后的初始化与抓取异常均按阶段覆写失败 `report.json`；未找到或无法启动浏览器时落盘 `BROWSER_UNAVAILABLE` 并退出码 `2`（绝不假绿）。

## 证据边界

`capture` 判 `PASS` 的实际条件为：`errors` 为空、`readyMs < 20000`、非叠加层步骤最大前景像素 `maxFgPixels > 0` 且最大相邻帧变化 `maxChangedPx > 0`。当合法清单的 `vocab` 为空时会跳过 `do`，当无替代外观或 `can.walk=false` 时会跳过对应换装/走路步骤；此时只要其他步骤产生前景与帧间变化仍会判 `PASS`，故 `PASS` 证明的是「manifest 合规、沙箱 CSP/CORS 下 20s 内就绪、三必选方法（`step`/`layout`/`do`）存在且已执行步骤无报错并产生真实画面变化」，不等同于每个可选/条件步骤均被覆盖。仍需在真宿主装扮页复核导入包大小提示与长期常驻表现。
