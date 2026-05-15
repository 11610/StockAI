# math-doc-team 任务运行时清单

- 团队配置:`.github/process/summary/teams/math-doc-team.md`
- 运行时工作区:`.github/process/tmp/math-doc-team/`
- 共享主稿:`.kimi/prompts/stock-math-model-expert.md`(Kimi 版,正在补全)与 `.github/agents/stock-math-model-expert.agent.md`(Copilot 版,待同步)

## 状态枚举

`pending` → `in_progress` → `completed` / `blocked`

## 任务表

| ID | 任务 | Handler | 状态 | 备注 |
|---|---|---|---|---|
| T01 | 完成数学专家文档主稿(§1-§13,LaTeX) | math-expert | partial | §1-§7 已落盘,§8-§13 待续 |
| T02 | 第 1 轮:macro-critic 对 §1-§5 提质疑 → `round-1-challenge.md` | macro-critic | pending | 重点:符号定义/EPC/阈值合理性 |
| T03 | 第 1 轮:math-expert 回应 → `round-1-response.md` | math-expert | pending | 逐条立场:接受/部分接受/拒绝/延期 |
| T04 | 第 2 轮:macro-critic 对 §6-§9 提质疑 → `round-2-challenge.md` | macro-critic | pending | 重点:任务类型/审核标准/异常分流 |
| T05 | 第 2 轮:math-expert 回应 → `round-2-response.md` | math-expert | pending | |
| T06 | 第 3 轮:macro-critic 对 §10-§13 提质疑 → `round-3-challenge.md` | macro-critic | pending | 重点:决策算法/示例/总结的可执行性 |
| T07 | 第 3 轮:math-expert 回应 → `round-3-response.md` | math-expert | pending | |
| T08 | 整体审核:macro-critic 全文一致性/流程清晰度/可落地性 → `full-review.md` | macro-critic | pending | |
| T09 | 最终修订:math-expert 整合三轮+整体审核 → `final-revision.md` 并改主稿 | math-expert | pending | |
| T10 | Lead 同步 Copilot 版 + diff 验证一致 | Lead | pending | 保留 Copilot frontmatter |
| T11 | Lead 清理 tmp,升级 summary 或删除 | Lead | pending | |

## 启动条件

- [x] `.claude/settings.json` 已开启 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`
- [ ] 用户重启 Claude Code 让 env 生效
- [ ] 用户告诉 Lead:`Create an agent team named math-doc-team ...`(见配置文件 §启动指令)

## 锁文件

- `D:\StockAI\.github\process\tmp\math-doc-team\.lock-math-expert`(空,作为持有标志)
- `D:\StockAI\.github\process\tmp\math-doc-team\.lock-macro-critic`
- `D:\StockAI\.github\process\tmp\math-doc-team\.lock-lead`

## 当前阻塞

用户切换到 Agent Teams 模式,正在等待:
1. 完成所有 Agent Teams 设置 ✅ 进行中
2. 用户重启 Claude Code 让 env 生效

## 下一步

1. Lead 把 SETUP.md / AGENTS.md / current.md 索引更新好
2. 在 process/log/ 留一行变更记录
3. 把"启动指令"原样发给用户,等用户重启后启动
