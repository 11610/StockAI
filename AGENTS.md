# AGENTS.md — A股 Agent 分析系统

> 本文档面向 AI Coding Agent，记录仓库事实、技术栈、运行方式与开发约束。阅读本文档前，不应假设任何未在代码中实际存在的目录或接口。

---

## 项目概述

本项目是一个基于 Agent 工作流的 **A股每日行情分析系统**，定位为由多角色 Agent 协作完成“宏观 → 板块 → 个股 → 审核 → 快照落盘 → 回测修正”的闭环分析流水线。

- **核心产出**：每日行情分析日报（JSON 结构化快照 + HTML/PDF 报告）
- **运行模式**：以 VS Code 聊天 Agent 为主入口，本地 CLI 脚本为辅助补跑入口
- **单主线原则**：不再使用双主线，不再使用锂矿主题深研主线；所有分析统一走“每日行情分析总指挥”单链路

---

## 技术栈与运行环境

| 项 | 实际值 |
|---|---|
| Python 版本 | 3.9.9（`pyvenv.cfg` 确认） |
| 虚拟环境 | 项目根目录 `.venv/`，`include-system-site-packages = false` |
| 操作系统 | Windows（PowerShell 为默认 Shell） |
| 核心数据依赖 | `akshare`、`pandas`、`numpy`、`requests` |
| 可选数据依赖 | `tushare`（需 Token，配置文件见下文） |
| 包管理 | **无** `requirements.txt`、`pyproject.toml`、`setup.py` 等传统依赖声明文件 |
| IDE 配置 | `.vscode/settings.json` 仅含 `python-envs.defaultEnvManager` |

**注意**：代码中广泛导入 `akshare`、`pandas`、`numpy`，实际运行前请确认当前解释器环境已安装这些包。若缺失，需手动 `pip install akshare pandas numpy requests`（以及可选的 `tushare`）。

---

## 代码组织结构

```
d:\StockAI
├── .github/
│   ├── agents/               # Copilot 遗留 Agent 提示词 (*.agent.md，参考用)
│   ├── process/              # 轻量过程文件（current.md、summary/、log/、tmp/）
│   ├── skills/               # 项目级 Skill 定义（与 .kimi/skills/ 同步）
│   ├── AGENT_CONTEXT.md      # 统一承接阅读顺序、架构边界、单主线流程
│   └── APIToken.md           # Tushare Token 配置（敏感，勿泄露）
├── .kimi/
│   ├── agents/               # Kimi Code CLI Agent 定义 (*.yaml)
│   ├── prompts/              # Kimi Agent 系统提示词 (*.md)
│   ├── skills/               # Kimi 项目级 Skill 定义
│   ├── config.toml           # Kimi 项目级配置（上下文防爆炸）
│   └── AGENTS.md             # Kimi 专用 Agent 指导
├── agent_runtime/            # Agent 运行实现层
│   ├── daily_commander/      # 总指挥：pipeline.py、entry.py
│   ├── macro_analyst/        # 宏观分析：service.py
│   ├── sector_scout/         # 板块筛选：service.py
│   ├── stock_picker/         # 个股筛选：service.py（A/B 轨内部候选分桶）
│   ├── stock_reviewer/       # 风险审核：service.py
│   ├── backtest_feedback/    # 回测修正：service.py、entry.py
│   └── analysis_logging.py   # 共享推理日志与错误累计工具
├── analysis/                 # 共享分析模块
│   ├── daily_analysis_pipeline.py  # 每日快照构建、渲染、保存、HTML/PDF 导出（核心大文件）
│   ├── fundamental.py              # 基本面分析器
│   ├── policy_expectation.py       # 政策事件抓取（gov.cn 官方源）与预期差分析
│   ├── trading_calendar.py         # A股交易日历（全项目统一入口）
│   └── ultimate_strategy.py        # 策略引擎核心数据类与过滤逻辑
├── backtest/
│   ├── backtest_policy_expectation.py  # 政策预期差研究/校验脚本（非每日必跑）
│   ├── macro_leadlag_review_pending/   # 数学建模专家审稿产物
│   └── results/                        # 历史快照、反馈摘要、HTML/PDF 报告
├── 金融分析知识库/           # 定性框架文档（Markdown，仅作辅助，不替代实时脚本）
├── main.py                   # 本地菜单封装（非 VS Code 聊天主入口）
├── run_daily_commander.py    # daily_commander CLI 薄封装
└── run_backtest_feedback_agent.py  # backtest_feedback CLI 薄封装
```

### 已删除/不存在的旧目录（严禁引用）

- `trading/`（原风险控制和信号生成模块已移除）
- `agents/backtest_feedback_agent.py`
- `run_backtest.py`
- `STRATEGY_MAINLINES.md`

### 活跃目录说明

- `data/` — **当前活跃的过程文件根目录**（取代 `.github/process/`），包含 `products/`、`inputs/`、`logs/`、`summary/`、`progress/`、`state/`、`tmp/` 等子目录。所有Agent产物、日志、summary 均写入此处。Copilot 和 Kimi 双轨共用。

代码中对上述旧模块的引用均已包裹在 `try/except` fallback 中，不应主动恢复或扩散调用。

---

## 入口与运行方式

### 真实主入口

| 平台 | 总指挥路由 | 子 Agent |
|------|-----------|---------|
| **Kimi Code CLI** | `.kimi/agents/stock-daily-router.yaml` | `.kimi/agents/*.yaml` |
| VS Code 聊天 (Copilot，遗留) | `.github/agents/stock-daily-router.agent.md` | `.github/agents/*.agent.md` |

Kimi 加载方式：
```powershell
kimi --agent-file .kimi/agents/stock-daily-router.yaml --config-file .kimi/config.toml
```

### 可选本地 CLI 入口

见 `CLAUDE.md` 的 Common Commands 段落。

### 运行目录产物

- `backtest/results/daily_analysis/YYYY-MM-DD.json` — 结构化快照
- `backtest/results/daily_analysis/YYYY-MM-DD-report.html` — HTML 日报
- `backtest/results/daily_analysis/YYYY-MM-DD-report.pdf` — PDF 日报
- `backtest/results/daily_feedback/` — 反馈修正配置与跟踪数据

---

## 构建与测试

- **无传统单元测试框架**：项目中没有 `pytest.ini`、`tox.ini`、`tests/` 目录或 `unittest` 用例。
- **可用性验证**：使用 CLI 的 `--smoke` 参数执行快速导入检查，例如：
  ```powershell
  python -m agent_runtime.daily_commander.entry --smoke
  ```
- **研究校验**：`backtest/backtest_policy_expectation.py` 承担对政策事件抽取逻辑的 sanity check 角色，输出事件研究表与择时对照曲线。
- **错误监控**：通过 `agent_runtime/analysis_logging.py` 的 `record_error_event` 累计运行时错误，同一错误键达到 3 次后自动生成 `summary/repeated-error-playbook.md`。

---

## 开发惯例与代码风格

### 1. 编码与类型注解
- 文件头统一使用 `from __future__ import annotations`。
- 广泛使用类型注解（`typing` 模块）。
- 源码注释与文档以中文为主。

### 2. 数据安全转换模式
- 几乎所有涉及外部 DataFrame 或 API 返回值的模块，都内联定义了 `_safe_float` 辅助函数，处理 `None`、逗号、百分号、空字符串等情况。
- DataFrame 列名匹配使用 `_match_column(df, keywords)`，以兼容 akshare 中文列名在不同版本中的差异。

### 3. 降级容错（Fallback）
- 对已被移除的 `trading.risk_control`、`trading.signal_generator`、`data.cache` 等模块，以及可选的 `tushare`、不稳定的 `analysis.cycle_analyzer_v2`，全部采用 `try/except` + fallback 类模式，确保缺失模块不会阻断主流程。
- **规则**：不应恢复这些已移除链路，也不应删除现有的 fallback（它们保护主流程）。

### 4. 日期处理规范
- **统一入口**：`analysis/trading_calendar.py` 是全项目唯一的交易日判断权威来源。
- **禁止**：直接把 `pandas.Timestamp` 与 `akshare` 返回的 `datetime.date` 混比；所有日期比较前应先通过 `_coerce_date` 或 `trading_calendar` 工具归一化为 `datetime.date`。

### 5. 过程文件机制

四类轻量过程文件（current / summary / log / tmp）。清理与升级规则详见 `.github/process/RULES.md`。

### 6. Agent 运行目录惯例
- 每个 `agent_runtime/<role>/` 下通常包含 `README.md`（近端说明）、`service.py`（核心逻辑），部分角色有 `entry.py`（CLI 入口）。
- `stock_picker` 内部使用 A/B 轨做候选分桶，这只是实现细节，不是项目双主线。

---

## 数据源与合规边界

### 权威数据源
- **A股行情/宏观/板块数据**：默认使用 `akshare`（开源 Python 金融数据接口库）。
- **高层政策语义事件**：默认优先使用 `analysis/policy_expectation.py` 对 `gov.cn` 官方要闻的自动抓取结果。
- **可选高级数据**：`tushare`，Token 统一配置在 `.github/APIToken.md`。

### 合规约束
- 第三方财经媒体或博主解读只能作为线索，不作为主事实源；输出结论前必须回到官方原文、交易所公告或公司公告核验。
- 不批量转载或长段摘录第三方文章正文，不把受版权或站点条款限制的内容当长期数据资产保存。
- `policy_events_manual.csv`（若存在）仅在 `include_manual=True` 时作为可选手工补充模板，不属于默认主流程。

---

## 关键引用约束

- **优先引用范围**：`agent_runtime/` 与 `analysis/` 下现存的脚本，不要扩散到不存在的目录。
- **禁止恢复**：Web、Push、Scheduler 等已移除链路。
- **禁止引用**：`STRATEGY_MAINLINES.md`、`trading/`、`agents/backtest_feedback_agent.py`、`run_backtest.py` 等已删除路径。
- **主入口边界**：不要把 `main.py` 写成聊天主入口。Kimi 聊天主入口固定为 `.kimi/agents/stock-daily-router.yaml`；Copilot 遗留入口为 `.github/agents/stock-daily-router.agent.md`。
- **回测脚本定位**：`backtest/backtest_policy_expectation.py` 是研究/校验脚本，不是每日 live 主链路。

---

## 安全与敏感信息

- `.github/APIToken.md` 存放 Tushare Token，属于敏感凭证，修改或引用时注意不要随代码提交到公开仓库。
- 分析日志（`backtest/results/`、`log/stock_decision_traces/`）可能包含市场结论，视场景决定是否外发。

---

## 最小阅读路径

见 `.github/AGENT_CONTEXT.md` 的读取顺序。本文档（AGENTS.md）的定位是确认仓库事实、数据源边界与禁止引用项。
