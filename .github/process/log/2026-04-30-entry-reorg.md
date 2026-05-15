# 2026-04-30 入口与过程机制收口

- 时间：2026-04-30
- 动作：把原先分散在 PROJECT_ARCHITECTURE.md、AGENT_MANUAL.md、AGENT_STRATEGY_GUIDE.md 的内容收口到 .github/AGENT_CONTEXT.md。
- 结果：统一入口面缩减为 AGENTS.md + 当前 .agent 文件 + .github/AGENT_CONTEXT.md。
- 影响：新会话进入时，不必先在三个顶层说明文档之间来回切换。

- 时间：2026-04-30
- 动作：新增 .github/process/ 下的 current、summary、log、tmp 四类过程文件与 RULES.md。
- 结果：过程信息优先以短事实、短结论、短索引保存，而不是长摘要。
- 影响：默认首读面更轻，必要时仍可按索引回读历史。