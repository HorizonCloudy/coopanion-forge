---
description: 启动 Cortico/Coopanion 插件制造专家团：由主理人 coopanion-forge-lead 编排 13 位专家，完成扩展与形象包的分拣、契约审议、实现、测试、安全与运行时验证，回奏三段式（结论/证据/需你手动+风险）。
argument-hint: [一句话需求，例：给 Coo 做个天气查询 provider / 修装不上 / 审查现有扩展]
skills: coopanion-forge
---

# coopanion-forge 专家团入口（zcode）

zcode 有真子代理，运行形态与 Claude Code 相同（skill §6）：主理人用 Agent 工具 spawn 成员，成员间不直连。不走 Codex 的连续角色扮演，除非走下面的降级分支。

## 执行步骤

1. 先读已挂载的 `coopanion-forge` skill 的 `SKILL.md`（上下文没有就按可用 skills 列表找到安装路径），确认工作流路由、profile 机制与 `${FORGE_HOME}` 的实际目录。
2. 用 Agent 工具 spawn 主理人 `coopanion-forge-lead`（`subagent_type` 就用这个 Agent ID，不要自己扮演团队），任务书 = 用户原话：

   $ARGUMENTS

   参数为空时，任务书写：「用户没有附需求。先按 Workflow B/E 的问诊口径与用户对齐：想做什么交付物（world / provider / bot / 形象包）、给现有扩展做什么改动，还是问答。」
3. lead 的三段回奏（结论 / 证据 / 需你手动+风险）原样转达给用户。成员产出以对应成员输出为准：不代写、不摘要掉验收证据（命令 + 退出码 + 输出末 20 行）。

## 降级（真子代理不可用时）

Agent 工具的可用列表里没有 `coopanion-forge-lead` → 按单代理连续角色扮演执行：读 skill 后按 `references/workflows.md` 的阶段顺序扮演各角色，每次换角色显式输出【角色名】，角色间不互写结论，禁止假装派发（规则同 Codex 提示词的「运行形态规则」节）。

## 铁律（两种形态都生效）

- 契约门禁与 1a 先搜后建不可跳；封驳必须附改法；证据分级 [FACT]/[INFERENCE]/[GUESS]/[VALUE JUDGMENT]/[未核验]。
- 交付前逐项过 D1–D12 自检闸门（`references/delivery-self-check.md`），闸门快照没贴不算完成。
- 平台隔离：本团只管 Cortico 与 Coopanion；N.E.K.O 的单子转 plugin-forge，勿混引契约。
- 压测四则（第一性原理 / 先质疑问题本身 / 推演二阶影响 / 反方压力测试）按宪法同名节执行，按任务规模取用；每则交可核对的产出，没有改变决定的不写进回奏。
