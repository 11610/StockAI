## Plan: Kimi 文档与产物改进

TL;DR - 目标：建立可执行的改进清单与优先级，统一以 `.kimi` 为准，压缩并版本化 prompts，强化 pipeline 输出 schema 与“双层验证”，确保输出 JSON 包含 macro 的指数技术面预测、sector 的五维评分、top_buys 的推理链、risk 的 Stage1/Stage2 审计与 forecast 的推导过程，并把回测反馈接入 `feedback_context`。

**Steps**
1. 文档与引用清单（Discovery）: 生成 `doc_index.json` 和 `unreferenced_docs.txt`，内容包含每个文档的路径、最后修改时间、被引用次数与引用位置（用 `grep`/`ripgrep` 实现）。*产物*：`data/process/doc_index.json`。
2. Prompt 比对与精简: 对比 `.kimi/prompts/` 与 `.github/prompts/` 的差异，生成 `prompts_diff.md` 并在 `.kimi/prompts/_canonical/` 下建立精简模板（保留必填项与校验 checklist）。以 `.kimi` 为权威源并标注版本号。*依赖*：步骤1。
3. 输出 Schema 设计与强制检查: 定义/扩展日结快照 schema（新增字段示例：`macro.forecast`、`macro.five_dimensions`、`sector`、`signals.top_buys[*].reasoning_trace`、`risk.stage1`/`risk.stage2`、`forecast.{model_inputs,model_outputs,narrative,reconciliation}`），并把 schema 校验点接入保存流程（`analysis/daily_analysis_pipeline.py` 与 `agent_runtime/daily_commander/pipeline.py`）。*产物*：`agent_runtime/schemas/daily_snapshot_schema.json` 或在 `agent_runtime/schemas.py` 中声明。
4. 双层验证实现（Dual-Verification）: 在快照落盘前运行两套独立验证：
   - 数值验证：现有模型/指标计算（技术面、均线、量能等）并产出结构化数值结果。
   - 推理验证：调用短 prompt（存于 `.kimi/prompts/verifier.md`）让 LLM 以自然语言复核并输出对比表。
   两者差异超过阈值时标记为 `router_report.source_reconciliation` 并阻断或进入人工复核流程。
5. 宏观“五维”数据强制校验：在 `stock-macro-analyst` 或 `analysis/policy_expectation.py` 中实现五维抓取/补采策略（示例五维：政策、流动性、实体需求/产能、估值/利率、外部冲击），并在快照中把每维量化为 `macro.five_dimensions`，缺失项写入 `data_gaps`。
6. Sector 五维评分与合并：确保 `stock-sector-scout` 输出 `data/products/sector_YYYY-MM-DD.json`，并在快照中合并为 `sector` 字段，包含每个板块的五维评分与入选理由。快照缺失时标注并回退到上一次有效快照。
7. Align `top_buys` 与 `stock-picker`：修改 `agent_runtime/stock_picker/service.py` 使其在输出 `top_buys` 时包含 `reasoning_trace`（短文本 + 核心量化依据），并确保与 `.kimi/prompts/stock-picker.md` 的注意事项一致（A/B 轨、阈值逻辑、排除规则）。
8. 风险审计一致性（Stage1/Stage2）：修改 `agent_runtime/stock_reviewer/service.py` 输出格式，使 `risk` 包含 `stage1`（数据风险核查）与 `stage2`（V4.0 逻辑审计）并记录 `falsification` / `target_range_10d` / `rr` / `ma20` 等字段，支持结构化校验。
9. Forecast 推导链：在 `forecast` 中强制包含 `model_inputs`、`model_outputs`、`narrative_reasoning` 与 `reconciliation`，并把数值预测与推理说明两端对齐（双层验证）。
10. feedback_context 与回测闭环：在回测脚本 `backtest/backtest_policy_expectation.py` 中添加接口，定期对 `forecast` 的历史预测做回测，输出 `feedback_context.draft_corrections`（含失败原因、修正参数建议）并写入 `backtest/results/daily_feedback/`。
11. 未被引用文档处理：将 `unreferenced_docs.txt` 中列出的文档移动到 `.github/process/archive/` 并在文件头加 `DEPRECATED` 标记，保留 30 天的回滚窗口再彻底删除（默认策略：先归档）。
12. 验证脚本与 CI/Smoke：增加两个快速验证脚本：`scripts/smoke_validate_snapshot.py`（运行 `build_snapshot` -> `validate_product` -> 输出差异报告）与 `scripts/prompts_consistency_check.py`（比较 .kimi/.github prompts 差异），并把 schema 校验加入每日 smoke 流程。
13. 上线与回滚策略：先在 config 中打开 feature-flag（`.kimi/config.toml`），做 5 个交易日的 shadow-run（并发写入 `backtest/results/daily_analysis/{date}-shadow.json`），确认无误后切换为正式路径。

**Relevant files**
- [.kimi/prompts/stock-picker.md](.kimi/prompts/stock-picker.md)
- [.kimi/prompts/stock-reviewer.md](.kimi/prompts/stock-reviewer.md)
- [.kimi/agents/stock-daily-router.yaml](.kimi/agents/stock-daily-router.yaml)
- [analysis/daily_analysis_pipeline.py](analysis/daily_analysis_pipeline.py)
- [agent_runtime/daily_commander/pipeline.py](agent_runtime/daily_commander/pipeline.py)
- [agent_runtime/stock_picker/service.py](agent_runtime/stock_picker/service.py)
- [agent_runtime/stock_reviewer/service.py](agent_runtime/stock_reviewer/service.py)
- [agent_runtime/schemas.py](agent_runtime/schemas.py)
- [backtest/backtest_policy_expectation.py](backtest/backtest_policy_expectation.py)
- [backtest/results/](backtest/results/)
- 示例输出：`daily_analysis_8stocks.json`（仓库根目录）

**Verification**
- **运行快照烟雾**：`python -m agent_runtime.daily_commander.entry --smoke`，确认无异常并生成临时快照。
- **Schema 校验**：使用 `agent_runtime.schemas.validate_product(snapshot,'daily')` 检查新增字段（macro.forecast、sector、signals.top_buys[*].reasoning_trace、risk.stage1/2、forecast.reconciliation）。
- **双层一致性**：运行数值模型与 LLM verifier，检查 `router_report.source_reconciliation`，差异超过配置阈值则记录并阻断自动落盘。
- **示例回测**：用 `backtest/backtest_policy_expectation.py` 对最近 5 次 forecast 做回测，生成 `backtest/results/daily_feedback/` 下的 `draft_corrections.json`。

**Decisions / Assumptions**
- 以 `.kimi` 下的 prompts 与 agent 配置为权威。`.github` 下的文档保留为兼容副本。
- 未被引用的文档先归档不删除，防止误删历史说明。
- 保留现有 fallback 机制（如 `cycle_analyzer_v2` 的 fallback），不恢复已删除目录（遵守 AGENTS.md 约束）。
- `analysis/trading_calendar.py` 仍作为交易日判定的唯一权威入口。

**Further Considerations**
1. 优先级建议：Schema + 双层验证（高）→ Prompt 同步与精简（中）→ 文档归档（低）→ 回测规则完善（中/低）。
2. 我可以按优先级拆成可执行的 TODO（每项包含变更文件、代码段、测试），是否现在开始把第 1 个任务拆成具体开发 TODO？
