# 内核移植记录 · profile_drift.py

## 2026-11-17 对上 7137346 的处置（本轮）

上游这一版把探针从 465 行扩到 943 行，而且它的目标是**单一上游** `Project-N-E-K-O/N.E.K.O`。
本仓这份是三上游路由（Cortico、Coopanion、cortico-extensions），结构不同。整份并过来等于重写，
风险大于收益：CI 里探针已经是阻塞步，搬坏一次就是把门禁自己搞红。本轮按条判定：

并过来的（1 条）：

- 1MiB 以上文件改走 raw 端点。本仓原来在 `body_state` 里把这种情况报成 `big` 就停住，锚点永远核不了。
  现在加了 `raw_url()` 与 `get_raw()`，`big` 分支去 raw 取正文。真机验过：
  Coopanion 的 `packages/.../speech/data/ja-ipadic.tsv.gz`（超过 1MiB）读出 6755 行。
  自检从 26 例涨到 30 例，新增四条钉住这个形状。

不并的（4 类）与理由：

1. 单一上游的取数与仓名常量。本仓靠前缀路由选仓，这是本仓存在的理由，不能换。
2. 符号锚与区间行号进门禁。上游那套为它自己的 profile 写法服务。本仓现在的锚点写法
   （见 profile 文件头「写锚点的四条规矩」）在 102 条上核出来是 0 漂移、0 核不了。
   要引入的话得先证明它能抓到本仓现有的漏，不能为了对齐而对齐。
3. 索引仓脚本名单与本仓 `INDEX_SCRIPTS`。上游那份是 N.E.K.O 的文件名。
4. 上游自测里针对 N.E.K.O 路径的用例。搬过来只会测一个本仓不用的分支。

下次 bump 的做法：先看 `git diff <上次ack的sha>..-- scripts/profile_drift.py（上游侧路径；本仓副本已归置到 tools/profile_drift.py）` 的上游侧改动，
按上面这个格式逐条判「并 / 不并 + 理由」，然后才跑 `--port-done`。别攒着。


## 2026-11-18 对上 c9f1c15 的处置（本轮）

上游这一段动了两次：`28d59ef`（FG-5 冒号区间尾号）与 `c9f1c15`（W10 的
`unresolvable()` 四条）。逐条判过：

| 上游改动 | 本仓处置 | 理由 |
|---|---|---|
| NUM_PATTERNS 补冒号区间；window_nums 收全部捕获组 | **已手搬** | 本仓正文形状正是 `:14-36`、`:500-503`，尾号不接收过假绿。自检 30 → 39 例 |
| 去重键加 tokens | **已手搬** | 旧键 (path, nums, weak) 会吞掉同号组第二条锚点 |
| SKIP_MARKS 改小句级；AMBIG_UPSTREAM；LOOSE_RE 去 lookahead；drift-ignore 标记 | **没搬** | 本件根本没有 `unresolvable()` / `LOOSE_RE` / `SKIP_MARKS` 这套「写法核不了」门禁。三个上游仓的路由由 PATH_RE 前缀决定，裸文件名进不了 collect，这套判据要连路由一起改才成立 |
| 内核 profile-neko.md 的锚点计数句 | 不适用 | 本件不携带那份文档 |

没搬的代价要说清，别记成「已对齐」：

- 本仓探针现在只看「全路径锚点」，**裸文件名 + 行号**这一类写法完全在门禁之外。
  实测 `profile-coopanion.md` 里这种形状有 **84 处**（脚本：`LOOSE_RE` 命中且无 `/`、
  再看 `window_nums(段)` 非空）。多数是散文巧合（`package.json` 后跟 `(01-cortico-core §7)`
  被读成行号 1），真锚点混在其中，分不清。
- 直接搬内核那套会一次报 84 条并阻塞 CI。要落地得先做两件事之一：
  ① 把 `(NN-名字 §N)` 这类文档交叉引用从 window_nums 的段里剔掉；
  ② 给本仓 profile 定一条写法规范（引用上游行必须写全路径）。
  两条都会改动判据语义，**留给 云玩家 拍板**，本轮不擅自动。
- 记录人：云朵。记录时间：2026-11-18。上游 sha `c9f1c15`。


## 2026-12-05 对上 4bdf1ce 的处置

上游侧 `git diff b9d9955..4bdf1ce -- scripts/profile_drift.py` 为空，另用 `cmp` 把仓外 incoming 与两个 sha 的 blob 各比一次，逐字节相同。没有可并项，ack 从 `b9d9955` 直接跟到 `4bdf1ce`。

同一天拿这份探针重核 profile 时踩到三个判据盲区，都是实测，不是推测：

1. 通过判据是「任一符号落在任一记录行或其下一行」。`this.push`、`warn`、`status`、`window` 这类满文件都有的词会把移位放过去：profile 里 `world.ts:652` 早已漂到 715，探针一直报对得上。
2. 路径没带可识别前缀时，它的行号被算到前一个路径头上：`manifest.ts:112-114 / strings.ts:15` 里的 15、16、33 落在 manifest.ts 的锚上。
3. 记录行落在大函数体内也算对得上，函数体内部挪动看不出来。

这一轮的处置是另写仓外脚本按「每个行号单独核」过一遍，查出的移位逐条读源码确认后改 profile；探针本体一个字没动。要不要收紧判据（例如要求记录行上必须有本行最贴邻的那个符号）属于判据语义改动，照上一节的做法留给仓主拍板。收紧前先知道代价：现在 124 条锚里有几十条是靠上面三种放宽通过的，一收紧会先红一片。


## 2026-12-06 对上 c4815b4 的处置

上游侧 `git diff 4bdf1ce..c4815b4 -- scripts/profile_drift.py` 只有一处功能改动，外加两行注释：PATH_RE 前缀白名单加 `nekopower`（N.E.K.O 上游把 nekoclaw 渠道改名为 nekopower，`config/nekoclaw_settings.py` → `config/nekopower_settings.py`）。

| 上游改动 | 本仓处置 | 理由 |
|---|---|---|
| PATH_RE 加 `nekopower` | **没搬** | 本件路由的是 Cortico / Coopanion 三个上游仓，`profile-coopanion.md` 不含任何 `nekopower/` 锚点；加了是死前缀。以后本仓若引用 N.E.K.O 路径再搬。 |

没有可并项，ack 从 `4bdf1ce` 跟到 `c4815b4`。记录人：云朵。记录时间：2026-12-06。
