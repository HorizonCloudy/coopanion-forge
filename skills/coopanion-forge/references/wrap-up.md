# 收尾手册（Workflow J · Cortico / Coopanion）

> 收尾 = 把这一轮真正做完：交付物打包、沙箱拆干净、垃圾文件删掉、工作空间归位。
> 前置：Workflow F / I 的结论已经写进回奏。删除不可逆，**先分类，再动手**。

## 0. 三条硬规矩

1. **先列后删**：每类对象先输出清单（路径 / 谁创建的 / 是否可再生 / 里面是什么），核对后才删。
2. **只删自己能重新生成的**：本轮产物、缓存、日志、临时目录、沙箱根。git 跟踪的文件、
   用户数据、`packages/` 下已安装的扩展、已发布的市场包、刚打好的交付包，一律不删。
3. **拿不准就问**：分类不了的文件保留原样，在回奏里列出路径与判断依据，等人决定。

## 1. 冻结证据（在删任何东西之前）

- 把回奏要用的证据落成文件：`pnpm check:extension` 输出、包内测试输出、压测结果、日志关键段、HTTP 返回。
- 最少保留：命令 + 退出码 + 输出末 20 行（本团验收证据硬格式）。
- 证据放在交付目录，别放在要被删的沙箱根里。

## 2. 拆沙箱（先停后删）

1. **停宿主**：先核 pid 与身份（记下的多半是 pnpm 包装进程，不是 Electron 主进程），
   再优雅停：向 core 进程发 SIGINT（Windows 用 Ctrl+C 或 SIGBREAK）。优雅停无效才
   `taskkill /PID <pid> /T /F` 兜底。
2. **核残留**：进程没了、`CORTICO_PORT`（dev 缺省 8848）已释放、`GET /api/status` 不再应答。
   确认不到就不许说「已停」，保留现场交人看。
3. **拆容器**：只对本轮启动的 Docker 项目 `docker compose -p <本轮项目名> down --volumes`。
   禁止裸 `docker system prune` / `docker volume prune`。
4. **删沙箱根**：本轮用的 `CORTICO_COMPANION_DATA` 空目录、`CORTICO_HOME` 隔离目录、日志目录，
   先 `ls` 确认只有本轮产物再整个删。
5. **删缓存**：`*-drift-cache/`、`*-kernel-incoming/` 这类可再生核对缓存。

## 3. 打包

- **扩展**：`pnpm check:extension <扩展包目录>` failures 为 0 之后 `pnpm pack`（或 `npm pack`）。
  包内容按 package.json 的 `files`；确认 describe 产物在包内、CHANGELOG 有当前版本段、
  icon / license / repository 齐。记录 tarball 路径 + sha256 + 文件数。
- **形象包**：把 `figure.json` 与素材打成 zip；核 `figure.json` 的引用文件全在包内，无 `.env`、无密钥。
- 打包前重跑：`pnpm typecheck && pnpm test`、`pnpm check:extension`、安全审计
  （`security_audit.py . --allow … --fail-unclear --strict-placeholder`）。
- 版本号只认 `.claude-plugin/plugin.json` 的 `version`；包内 package.json 对得上这一处。

## 4. 清垃圾文件

只清本轮在沙箱 / 工作目录里生成的那一份；仓里被 git 跟踪的同名文件不动。

| 类别 | 例子 | 判据 |
|---|---|---|
| 构建产物 | `dist/`、`*.tsbuildinfo`、`coverage/`、`.vitest/` | 可重新生成 |
| 日志与临时文件 | `*.log`、`*.tmp`、crash dump、pnpm debug 日志 | 沙箱内的才删 |
| 一次性脚本与报告 | 本轮为核对 / 打补丁写的脚本、中间 JSON | 先确认已入 AUDIT 或回奏 |
| 下载物 | 上游 tarball、clone 的临时仓库（含 Cortico / Coopanion 检出） | 除非用户要保留 |
| 系统垃圾 | `Thumbs.db`、`.DS_Store`、`desktop.ini` | 只在工作目录 |

禁止删：`.git/`、`node_modules/`（依赖）、pnpm store、`data/` 与 `logs/` 里的用户内容、
仓内已跟踪文件、宿主安装目录里的扩展。

## 5. 整理工作空间

- 工作空间根只留仓目录；报告、压测计划与结果、一次性脚本各归一处（交付目录或仓外临时目录），
  并写头注释说明来源与日期。
- 每个仓 `git status`：要么干净，要么只剩你准备提交的改动。
- 回奏给整理后的目录树（两层足够）。

## 6. 收尾回奏（接在三段回奏之后）

```
## 收尾
- 沙箱：已停 <证据>；残留：无 / 列出
- 打包：<包路径> sha256=<...> 文件数=<n>；包内容核对：无密钥 / 无缓存 / 无沙箱路径
- 已删除：<路径清单，按类别>
- 保留：<路径 + 原因>
- 待你决定：<分类不了的文件 / 要保留的下载物>
```

没做的项写「未做 + 原因」，不许留空或写「已清理」了事。

## 7. 常见假绿

- 只删 `dist/` 就报「已清理」，沙箱根、容器、隔离数据目录还在。
- 宿主还在跑就删了数据目录，下次启动端口被旧进程占着，连上的是旧进程。
- 打包前没重跑安全审计，把密钥打进 npm 包。
- 把用户下载 / 生成的文件当垃圾删了。
- `docker system prune` 顺手跑，删掉别人项目的镜像与卷。
- 回奏写「已整理」，但不给删除清单与保留清单。
