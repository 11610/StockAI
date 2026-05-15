# 仓库基线

## 事实

- VS Code 聊天主入口是 .github/agents/stock-daily-router.agent.md。
- main.py、run_daily_commander.py、run_backtest_feedback_agent.py 只是本地 CLI 包装，不是聊天主入口。
- 项目只保留一条主线：宏观 -> 板块 -> 个股 -> 审核 -> 回测修正。
- stock_picker 的 A/B 轨只是内部候选分桶，不是项目双主线。
- 回测修正直接实现在 agent_runtime/backtest_feedback/service.py。

## 结论

- 新会话不应再把 main.py、旧双主线或已删除模块当成入口面。
- 统一入口面应收口到 AGENTS.md + .github/AGENT_CONTEXT.md + 当前 .agent 文件。

## 索引

- 如需看目录边界与阅读顺序：.github/AGENT_CONTEXT.md
- 如需看当前状态：.github/process/current.md
- 如需看这次收口过程：log/2026-04-30-entry-reorg.md