# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Reading Order

Before non-trivial work, follow the reading order in `.github/AGENT_CONTEXT.md`.

## Project Overview

A股 daily stock analysis system built as a multi-agent workflow. Single mainline pipeline: **macro → sector → stock picking → review → snapshot persistence → backtest feedback**. The real entry point is the VS Code chat agent at `.github/agents/stock-daily-router.agent.md`; CLI scripts are auxiliary.

## Tech Stack & Environment

- **Python 3.9.9** in `.venv/` at repo root (`include-system-site-packages = false`).
- **Windows / bash** — use Unix shell syntax for paths and redirects.
- Core deps: `akshare`, `pandas`, `numpy`, `requests` (must be installed manually — there is **no** `requirements.txt`, `pyproject.toml`, or `setup.py`).
- Optional: `tushare` (token in `.github/APIToken.md`).
- No traditional test framework (`pytest`, `tests/`, `unittest` are not present).

## Common Commands

```bash
# Daily commander (full pipeline)
python run_daily_commander.py
python -m agent_runtime.daily_commander.entry --smoke      # import smoke check only
python -m agent_runtime.daily_commander.entry --no-save    # run without persisting snapshot

# Backtest feedback
python run_backtest_feedback_agent.py
python -m agent_runtime.backtest_feedback.entry --save-only
python -m agent_runtime.backtest_feedback.entry --evaluate-only --limit 30 --lookahead 1,3,5,10

# Local interactive menu (debug only — NOT the chat entry point)
python main.py

# Policy expectation research (not part of daily live pipeline)
python backtest/backtest_policy_expectation.py
```

## Architecture

### Two-layer split

- **`agent_runtime/<role>/`** — agent-facing orchestration layer. Each role has `service.py` (logic), some have `entry.py` (CLI), all have `README.md`.
- **`analysis/`** — shared implementation. `daily_analysis_pipeline.py` is the core (snapshot build/render/save/HTML/PDF export). `trading_calendar.py` is the **only** authoritative trading-day source.

`agent_runtime/daily_commander/pipeline.py` is a thin wrapper over `analysis/daily_analysis_pipeline.py` — agents read the wrapper, not the implementation, unless deeper inspection is needed.

### Output artifacts

Saving a snapshot via `save_snapshot()` automatically exports HTML and PDF reports alongside it:

```
backtest/results/daily_analysis/{YYYY-MM-DD}.json
backtest/results/daily_analysis/{YYYY-MM-DD}-report.html
backtest/results/daily_analysis/{YYYY-MM-DD}-report.pdf
backtest/results/daily_analysis/latest.json | latest-report.html | latest-report.pdf
backtest/results/daily_feedback/...                 # feedback adjustments + tracking
```

### Process files

`.github/process/` is a four-tier short-form notebook (current → summary → log → tmp). Cleanup rules in `.github/process/RULES.md`. Errors that hit count ≥ 3 in `error_registry.json` are auto-promoted to `summary/repeated-error-playbook.md` by `agent_runtime/analysis_logging.py`.

## Coding Conventions

- File header: `from __future__ import annotations`. Type hints throughout. Comments and docstrings in Chinese.
- **`_safe_float` pattern** — almost every module that touches akshare/external DataFrames defines its own `_safe_float` to handle `None`, commas, `%`, empty strings.
- **`_match_column(df, keywords)`** — used to tolerate akshare's Chinese column-name drift across versions.
- **Date handling** — never compare `pandas.Timestamp` to akshare's `datetime.date` directly. Normalize via `_coerce_date` or the helpers in `analysis/trading_calendar.py` first.
- **Fallback pattern** — references to removed modules (`trading.risk_control`, `trading.signal_generator`, `data.cache`) and unstable optionals (`tushare`, `analysis.cycle_analyzer_v2`) are wrapped in `try/except` with fallback classes. **Do not** restore the removed modules and **do not** delete the existing fallbacks; they protect the main flow.

## Hard Constraints

- **Removed paths — never reintroduce or import**: `trading/`, `data/`, `agents/backtest_feedback_agent.py`, `run_backtest.py`, `STRATEGY_MAINLINES.md`.
- **Single mainline only** — there is no dual mainline. The A/B buckets in `stock_picker` are an internal candidate split, not project-level mainlines.
- **Real chat entry is the router agent**, not `main.py`. Don't promote `main.py` or any CLI script into the chat entry role.
- **Data source priority** — `akshare` for prices/macro/sector; `analysis/policy_expectation.py` (gov.cn) for policy events. Third-party media/blogs are leads only, never primary sources; verify against official documents before concluding.
- **Tushare token** lives in `.github/APIToken.md` — sensitive, do not commit elsewhere or echo to logs.
- **`backtest/backtest_policy_expectation.py`** is research/validation, not part of the daily live pipeline.

## Task Templates

When performing the following tasks, adhere to these structured templates to ensure consistency and completeness.

### 1. Analysis Report Generation Template (分析报告生成模板)

Use this when generating daily/sector/stock analysis reports.

**Required Structure:**

1. **宏观环境概览** — 当日大盘走势、量能、北向资金、汇率/美债等外围影响
2. **政策与事件驱动** — 提取 `analysis/policy_expectation.py` 抓取到的gov.cn官方政策，区分"已落地"vs"预期中"
3. **行业轮动信号** — 基于 `sector_scout` 输出，列出强势板块及资金流向（必须有具体数据支撑）
4. **选股逻辑与标的** — 每只候选股必须包含：
   - 入选理由（量化信号 + 基本面/政策契合点）
   - 关键指标（PE/PB、成交额、近期波动率）
   - 风险等级（高/中/低）
   - 建议仓位与持有周期
5. **风险提示** — 系统性风险、板块回调风险、个股黑天鹅
6. **次日操作计划** — 明确的买入/卖出/观望建议，附带条件触发价格

**Output Rules:**
- 全部使用中文，数据保留原始数值（不要四舍五入掩盖精度）
- 引用数据源时必须标注：akshare接口名、日期、字段名
- 若某项数据缺失，标注"数据缺失"并说明影响，不要编造

### 2. Stock Picking Decision Review Checklist (选股决策审查清单)

Use this when reviewing or validating stock picks before finalizing a snapshot.

**Mandatory Checks:**

- [ ] **数据时效性** — 价格/财务数据是否为最新交易日？akshare返回的日期是否与 `trading_calendar.py` 一致？
- [ ] ** hard constraints 校验** — 标的是否涉及已删除模块(`trading/`、`data/`)的遗留逻辑？是否在STRATEGY_MAINLINES.md中被错误引用？
- [ ] **信号一致性** — macro_analyst → sector_scout → stock_picker 的传导链是否自洽？有无逻辑断裂？
- [ ] **风险控制** — 单票仓位建议是否超过组合风险上限？是否设置了止损/止盈条件？
- [ ] **政策验证** — 若选股理由涉及政策预期，是否在gov.cn有官方文件佐证？第三方媒体观点仅作参考，不得作为核心依据。
- [ ] **历史回测** — 相同逻辑在历史3个相似 macro 环境下表现如何？`backtest_feedback` 是否有相关记录？
- [ ] **fallback 安全** — 若 akshare 接口异常，当前逻辑是否会优雅降级到 fallback？降级后的信号是否仍可靠？
- [ ] **输出完整性** — snapshot JSON 是否包含所有必填字段（analysis_date、macro、cycle、signals、risk、forecast）？

**Review Output Format:**
```
审查结论: 通过 / 有条件通过 / 不通过
关键问题: [若无则写"无"]
修正建议: [具体 actionable items]
```

### 3. Snapshot Comparison Rules (快照对比规则)

Use this when comparing two or more daily analysis snapshots.

**Comparison Dimensions:**

1. **日期对齐** — 只对比相邻交易日或相同 macro 环境下的快照，跨长假/重大政策窗口期需注明时间断层
2. **宏观信号变化** — macro 评分、周期定位、政策预期的diff，量化变化幅度
3. **行业轮动迁移** — 上一期强势板块是否持续？新进入板块的资金来源（增量/存量迁移）？
4. **选股池变动** — 新增/剔除/保留标的及原因，组合集中度变化
5. **风险指标漂移** — 组合beta、最大回撤预期、波动率变化
6. **反馈闭环** — `backtest_feedback` 对上一期预测的修正建议是否在本期得到体现？

**Delta Output Format:**
```
| 维度 | 上期 ({date}) | 本期 ({date}) | 变化 | 解读 |
|------|---------------|---------------|------|------|
| ...  | ...           | ...           | ...  | ...  |
```

**Actionable Insights:**
- 若连续2期宏观信号方向一致但选股池无变化 → 检查是否陷入路径依赖
- 若行业轮动速度过快（单日切换 >3 个板块）→ 标记为噪音，建议放宽 sector_scout 阈值
- 若 backtest_feedback 评分连续下降 → 优先审查 `stock_picker` 的打分权重
