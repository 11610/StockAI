# 当前状态

- 当前统一入口：先读 AGENTS.md，再读 `.kimi/agents/*.yaml`，然后读 `.github/AGENT_CONTEXT.md`。
- 当前过程文件机制：默认首读 `data/summary/current.md` 与相关 `data/summary/` 卡片；log 仅按索引回读 `data/logs/`。
- 当前工作流：单主线为 宏观 -> 板块 -> 个股 -> 审核 -> 回测修正。
- 当前真实聊天入口：`.kimi/agents/stock-daily-router.yaml`（Kimi Code CLI）。
- 当前可选本地 CLI：`run_daily_commander.py`、`run_backtest_feedback_agent.py`。
- 当前工作流纪律：`.kimi/skills/workflow-discipline/SKILL.md`（先调研 → 再规划 → 后执行）。

## 当前优先 summary

- 架构与入口基线：`data/summary/repo-baseline.md`
- **架构框架与缺陷分析（必读 Skill）：`.kimi/skills/project-context/SKILL.md`**
- 推理与错误日志策略：`data/summary/agent-logging-policy.md`
- 重复错误固定流程：`data/summary/repeated-error-playbook.md`
- Agent 行为质量错误手册：`data/summary/agent-quality-playbook.md`
- Agent Teams 协议：`data/summary/agent-teams-protocol.md`
- 工作流纪律规范：`data/summary/workflow-discipline.md`
- 已注册团队(3 个):
  - `data/summary/teams/stock-daily-team.md`
  - `data/summary/teams/math-doc-team.md`
  - `data/summary/teams/maintenance-team.md`

## 当前可回读 log

- 推理日志与错误累计：`data/logs/`
- 历史决策轨迹：`data/logs/stock_decision_traces/`

## 2026-05-10 核心基础设施强制合规机制（已实施）

1. 过程文件机制：tmp → summary → log → current 索引。
2. 推理日志强制：每个Agent运行后必须留下 trace。
3. 错误累计：同键 3 次后自动/手工固化到 repeated-error-playbook。
4. 禁止角色扮演：单Agent不得代替多Agent协作。
5. **工作流纪律**：先调研 → 再规划（SetTodoList） → 后执行。

## 路径迁移声明

过程文件已从 `.github/process/` 迁移到 `data/`。Copilot 和 Kimi 双轨共用 `data/` 目录。

## 2026-05-11 今日复盘与持仓分析（本次会话产出）

- **HTML报告**：`data/products/report_2026-05-11.html`
- **PDF报告**：`data/products/report_2026-05-11.pdf`
- **分析日期**：2026-05-11
- **核心结论**：沪指涨1.08%收复4200点，创业板大涨3.5%，成交3.57万亿。宏观评级中性偏多，仓位建议5~6成。持仓中锂矿（天齐/中矿）处于周期底部可持有，海螺水泥和隆基绿能承压建议减仓。
- **独立Agent状态**：orchestrator已修复文件名映射并启动，但独立Kimi CLI进程因环境配置问题（LLM not set）退出。总指挥基于实时数据完成手动分析汇总。
- **数据产物**：`data/tmp/macro_2026-05-11.json`、`data/tmp/sector_rank_2026-05-11.json`、`data/tmp/portfolio_2026-05-11.json`

## 2026-05-11 晚间复盘与持仓深度分析（本次会话产出）

- **Markdown报告**：`data/products/report_2026-05-11_v2.md`
- **分析日期**：2026-05-11
- **核心结论**：
  - 宏观：CPI同比+1.2%、PPI同比+2.8%（从-3.6%大幅回升），经济复苏确认。上证4225点，成交3.57万亿，情绪火热
  - 持仓诊断：上海电气+9.47%接近涨停（持有但警惕过热）；天齐锂业周期复苏可持有；中矿资源-2.44%短期偏弱需关注MA20；海螺水泥底部反弹；隆基绿能拐点未确认控仓
  - ETF：港股创新药/中概互联/稀有金属持有；酒ETF防御底仓；日经ETF海外分散
- **执行状态**：macro_analyst/sector_scout子Agent因akshare网络超时；总指挥基于既有产物+实时脚本完成汇总
- **数据限制**：ETF实时数据因akshare Connection aborted未能获取，基于板块环境推断

- [2026-05-11 21:21:00] 2026-05-11 | 完成 | 日报: D:\StockAI\backtest\results\daily_analysis\2026-05-11.json
- [2026-05-11 21:31:59] 2026-05-11 | 完成 | 日报: D:\StockAI\backtest\results\daily_analysis\2026-05-11.json
- [2026-05-11 21:58:58] 2026-05-11 | 完成 | 日报: D:\StockAI\backtest\results\daily_analysis\2026-05-11.json
- [2026-05-12 11:25:39] 2026-05-12 | 完成 | 日报: D:\StockAI\backtest\results\daily_analysis\2026-05-12.json

## [2026-05-12 12:57:03] claude_analysis

**Claude 对话推理记录**
- 修复 race condition: schema 校验增强 + orchestrator action 映射修复
- 增强浏览器 fallback: 新增指数行情 + 融资融券抓取接口
- 增强 Agent prompt: AI 兜底时强制字段完整性 + 数据来源标注
- 修复过程文件机制: ProcessContext 新增 update_current + promote_tmp_to_summary

## [2026-05-12 12:57:03] claude_analysis

## [2026-05-12 13:49:42] macro_analyst (run: macro_analyst_134942_0761)

## [2026-05-12 13:52:32] sector_scout (run: sector_scout_135232_6709)

## [2026-05-12 13:57:51] backtest_feedback (run: backtest_feedback_135647_bdcd)

## [2026-05-12 14:14:34] stock_picker (run: stock_picker_141434_fa2c)

## [2026-05-12 14:16:29] stock_picker (run: stock_picker_141629_0405)

## [2026-05-12 15:03:34] macro_analyst (run: macro_analyst_150334_d10d)

## [2026-05-12 15:08:42] sector_scout (run: sector_scout_150842_9780)

**已执行阶段**: sector

## [2026-05-12 15:09:09] backtest_feedback (run: backtest_feedback_150805_b956)

## [2026-05-12 15:14:31] stock_picker (run: stock_picker_151431_fa16)

## [2026-05-12 15:15:20] stock_picker (run: stock_picker_151520_606e)

## [2026-05-12 15:17:09] backtest_feedback (run: backtest_feedback_151603_3504)

## [2026-05-12 15:20:06] backtest_feedback (run: backtest_feedback_151905_1cd6)

## [2026-05-12 15:53:40] sector_scout (run: sector_scout_155340_9a93)

## [2026-05-12 15:55:08] macro_analyst (run: macro_analyst_155508_57f8)

**已执行阶段**: macro

## [2026-05-12 15:57:41] backtest_feedback (run: backtest_feedback_155640_bb77)

## [2026-05-12 15:57:54] daily_commander (run: daily_commander_155750_ba48)

**日报汇总完成**
- 日报路径: D:\StockAI\backtest\results\daily_analysis\2026-05-12.json
- 产物来源: Agent产物

## [2026-05-12 15:57:54] daily_commander (run: daily_commander_155750_ba48)

## [2026-05-12 16:11:26] stock_picker (run: stock_picker_161122_7c9f)

## [2026-05-12 16:19:27] stock_picker (run: stock_picker_161926_285b)

## [2026-05-12 16:24:25] stock_picker (run: stock_picker_162425_6b2b)

## [2026-05-12 16:43:00] macro_analyst (run: macro_analyst_164300_e8a3)

**已执行阶段**: macro

## [2026-05-12 16:45:45] sector_scout (run: sector_scout_164545_a880)

## [2026-05-12 17:10:22] stock_picker (run: stock_picker_171022_e765)

## [2026-05-12 17:17:04] stock_reviewer (run: stock_reviewer_171704_21f6)

**已执行阶段**: reviewer

## [2026-05-12 17:18:50] backtest_feedback (run: backtest_feedback_171748_ae00)

## [2026-05-12 17:19:00] daily_commander (run: daily_commander_171856_2a96)

**日报汇总完成**
- 日报路径: D:\StockAI\backtest\results\daily_analysis\2026-05-12.json
- 产物来源: Agent产物

## [2026-05-12 17:19:00] daily_commander (run: daily_commander_171856_2a96)

## [2026-05-12 17:21:20] stock_reviewer (run: stock_reviewer_172120_229b)

**已执行阶段**: reviewer

## [2026-05-14 21:59:04] macro_analyst (run: macro_analyst_215904_b7b6)

## [2026-05-14 22:05:44] sector_scout (run: sector_scout_220544_5deb)

**已执行阶段**: sector

## [2026-05-14 22:13:01] stock_picker (run: stock_picker_221301_ab8d)

**已执行阶段**: picker

## [2026-05-14 22:27:59] stock_reviewer (run: stock_reviewer_222759_eaea)

**已执行阶段**: reviewer

## [2026-05-14 22:30:01] backtest_feedback (run: backtest_feedback_222820_371b)

## [2026-05-14 22:31:31] backtest_feedback (run: backtest_feedback_222949_46c9)

## [2026-05-14 22:49:48] backtest_feedback (run: backtest_feedback_224746_e4d5)

## [2026-05-14 23:06:02] daily_commander (run: daily_commander_230602_1a29)

**日报汇总完成**
- 日报路径: D:\StockAI\backtest\results\daily_analysis\2026-05-12.json
- 产物来源: Agent产物

## [2026-05-14 23:06:02] daily_commander (run: daily_commander_230602_1a29)

## [2026-05-14 23:09:46] backtest_feedback (run: backtest_feedback_230946_54af)
