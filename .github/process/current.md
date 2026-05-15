# 当前状态

- 当前统一入口：先读 AGENTS.md，再读当前 .agent/.yaml 文件，然后读 .github/AGENT_CONTEXT.md。
- 当前过程文件机制：默认首读 `data/summary/current.md` 与相关 `data/summary/` 卡片；log 仅按索引回读 `data/logs/`。`.github/process/` 保留为只读参考。
- 当前工作流：单主线为 宏观 -> 板块 -> 个股 -> 审核 -> 回测修正。
- 当前真实聊天入口：
  - **Kimi Code CLI**: `.kimi/agents/stock-daily-router.yaml`（推荐）
  - **VS Code Chat (Copilot)**: `.github/agents/stock-daily-router.agent.md`（兼容）
- 当前可选本地 CLI：`run_daily_commander.py`、`run_backtest_feedback_agent.py`，不是聊天主入口。
- 当前政策事件边界：官方源优先，第三方解读仅作线索。

## 当前优先 summary

- 架构与入口基线：summary/repo-baseline.md
- 推理与错误日志策略：summary/agent-logging-policy.md
- 重复错误固定流程：summary/repeated-error-playbook.md（运行期接口错误）
- Agent 行为质量错误手册：summary/agent-quality-playbook.md（行为/输出层错误）
- Agent Teams 协议(Claude Code + Kimi 双轨)：summary/agent-teams-protocol.md
- 已注册团队(3 个):
  - summary/teams/stock-daily-team.md(每日行情分析,Lead = stock-daily-router)
  - summary/teams/math-doc-team.md(数学文档审核,Lead = 主会话)
  - summary/teams/maintenance-team.md(项目维护重构,Lead = maintenance-router)

## 当前可回读 log

- 文档与入口收口调整：log/2026-04-30-entry-reorg.md
- 推理日志与错误累计接入：log/2026-04-30-decision-logging.md
- Agent Teams 启用与协议落地:log/2026-05-10-agent-teams-setup.md
- Team 矩阵扩展(stock-daily-team + maintenance-team):log/2026-05-10-team-roster-expansion.md

> ⚠️ **路径迁移声明**：过程文件已从 `.github/process/` 迁移到 `data/`。新产物写入 `data/products/`，日志写入 `data/logs/`，summary 写入 `data/summary/`。Copilot 和 Kimi 双轨共用 `data/` 目录。

## 2026-05-10 核心基础设施强制合规机制（已实施）

为防止 Agent "偷懒" 绕过过程文件机制（tmp/ → summary/ → log/ → current.md），已在代码层面注入强制检查：

### 强制入口（不传 ProcessContext 则抛 ProcessComplianceError 阻断执行）
- `agent_runtime.stock_picker.service.pick_stock_candidates(..., context=ProcessContext)`
- `agent_runtime.stock_reviewer.service.review_candidates(..., context=ProcessContext)`
- `agent_runtime.daily_commander.pipeline.build_snapshot(..., context=ProcessContext)`
- `agent_runtime.daily_commander.pipeline.save_snapshot(..., context=ProcessContext)`

### 新增基础设施
- `agent_runtime/analysis_logging.py` 新增 `ProcessContext` 数据类和 `ProcessComplianceError` 异常类
- `.kimi/prompts/stock-daily-router.md` 已将过程文件机制从建议升级为**强制**，并给出 `ProcessContext` 创建代码示例

### 已修复调用点
- `agent_runtime/daily_commander/entry.py` — `run_daily_commander()` 内自动创建 `ProcessContext` 并传入
- `run_daily_pipeline_8stocks.py` — 传入 `context=process_ctx`
- `run_daily_pipeline_8stocks_v2.py` — 传入 `context=process_ctx`
- `agent_runtime/stock_picker/service.py` `__main__` 测试代码 — 传入 `process_context=_ctx`
- `agent_runtime/stock_reviewer/service.py` `__main__` 测试代码 — 传入 `context=_ctx`

### 验证结果
所有修改后模块导入正常，缺少 ProcessContext 时正确抛出 `ProcessComplianceError`。

---

## 2026-05-10 架构修正：总指挥必须派遣独立子Agent

**修正原因**：此前误将多Agent编排下沉到 `entry.py` 代码层（直接调用 service 函数），违背了"总指挥派发任务给独立子Agent"的设计原则。已做如下修正：

### Agent 层（角色契约）
- `.kimi/prompts/stock-daily-router.md` 已明确：**总指挥必须通过 `Agent` 工具派遣独立的子Agent**，禁止在当前会话中直接调用 `agent_runtime/*/service.py` 的函数来完成分析
- 五个阶段必须由五个独立的 Agent 实例分别执行：
  1. `stock-macro-analyst`（宏观分析师）
  2. `stock-sector-scout`（板块侦察员）
  3. `stock-picker`（个股筛选员）
  4. `stock-reviewer`（风险审核员）
  5. `backtest-feedback`（回测修正，按需）

### 代码层调整
- `agent_runtime/daily_commander/entry.py`：恢复为 CLI 透传入口，不再在代码层强制编排四个 service。CLI 入口直接调用 `build_snapshot()` → `save_snapshot()`，用于本地快速调试
- `agent_runtime/daily_commander/pipeline.py`：`build_snapshot` / `save_snapshot` 移除 `context.require_stages()` 强制检查（该检查不应在 CLI 层阻断 Agent 层的正常落盘）

### Stage Registry 保留定位
- `ProcessContext.register_stage()` / `require_stages()` / `get_stage_report()` 仍然保留，但**从"强制阻断"降级为"审计追踪"**
- 子Agent内部仍可调用 `register_stage()` 记录自己的执行痕迹，供后续审计和调试使用
- 总指挥 Agent 可以通过检查子Agent写入的过程文件（`tmp/`、`log/`）来确认各阶段是否真实执行

### 过程文件机制不变
- `ProcessContext` 强制参数仍然有效：所有 service 入口必须传入 `ProcessContext`，否则抛 `ProcessComplianceError`
- 子Agent内部必须使用 `ProcessContext` 写入 `tmp/` 和 `log/`，确保分析痕迹可追溯