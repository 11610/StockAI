---
name: project-context
description: "StockAI 项目全局上下文。包含完整架构框架、数据流、已知缺陷与架构债务。每次 Agent 启动时自动注入。详细长文使用显示引用组织，便于 AI 按需聚焦。"
---

# StockAI 项目全局上下文

> 本文档是 AI 理解本项目的"灵魂"基线。每次会话启动时自动合并到 Agent 上下文中。
> 更新日期：2026-05-11
> 详细展开版（含完整影响评估与修复方向）见：`data/summary/stockai-architecture-and-gaps.md`

---

## 一、整体架构框架（V3 强制模式 B）

```
┌─────────────────────────────────────────────────────────────────┐
│                         CLI / 聊天入口                           │
│   entry.py ──► orchestrator.run_orchestration()                 │
└──────────────────────────┬──────────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                    AnalysisStateMachine（状态机）                 │
│  idle → macro_done → sector_done → stock_done → review_done     │
│           → report_done                                         │
│  • 状态持久化: data/state/state_{date}.json                     │
│  • 断点续行: 从低到高推断已完成的阶段                            │
│  • 产物校验: 每个阶段就绪后调用 validate_product()               │
└──────────────────────────┬──────────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                    串行 Agent 调度（强制模式 B）                  │
│                                                                 │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐        │
│  │ macro_analyst│───►│ sector_scout │───►│ stock_picker │       │
│  └─────────────┘    └─────────────┘    └─────────────┘        │
│       macro_*.json       sector_*.json      stock_*.json       │
│                                                                 │
│  ┌─────────────┐    ┌─────────────────────────────────────┐   │
│  │stock_reviewer│───►│  run_report_stage()                  │   │
│  └─────────────┘    │  • build_snapshot_from_products()    │   │
│      review_*.json   │  • fallback → pipeline.build_snapshot│   │
│                      │  • save_daily_analysis_snapshot()    │   │
│                      │  • HTML/PDF 导出                     │   │
│                      │  • backtest_feedback.run_feedback_loop│   │
│                      └─────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘

IPC 机制：subprocess.Popen 启动 Kimi CLI 独立进程
上下文传递：data/inputs/agent_input_{type}_{date}.json（文件级，避免 prompt 过长）
产物目录：data/products/{macro,sector,stock,review}_{date}.json
保活机制：HeartbeatMonitor 每 30 秒写入 data/heartbeat.txt
进程检测：启动 3 秒后 poll() 检查，崩溃立即 fallback
```

**核心设计哲学**：Agent 优先、本地 fallback、强制合规、多层降级。

> 📄 架构详细说明、文件关系、交互边界见：`data/summary/stockai-architecture-and-gaps.md#一整体架构框架`

---

## 二、已完成的核心工作

| 类别 | 已完成项 |
|------|---------|
| **架构** | 强制模式 B 独占（删除模式 A）、串行执行、文件原子写入、进程存活检测（3 秒 poll） |
| **产物** | 4 个产物统一写入 `data/products/`、Schema 校验接入、产物保留 2 天自动清理 |
| **Pipeline** | `build_snapshot_from_products()` 优先组装、回测修正闭环（orchestrator 内统一触发） |
| **Agent Prompt** | 6 步强制流程 + 四级数据降级（akshare → Playwright → SearchWeb → AI模型兜底） |
| **合规** | ProcessContext 强制（picker/reviewer）、工作流纪律持久化、错误 3 次固化 |
| **代码质量** | urlopen 资源泄漏修复、trading.* fallback 移除、魔法值提取（sector_scout/picker/reviewer/pipeline） |
| **CLI** | `--input` 参数透传、`--smoke` 快速检查、交易日自动切换 |
| **文档** | 双轨同步（Copilot/Kimi）、current.md 迁移、workflow-discipline Skill |

---

## 三、关键模块与职责

| 模块 | 文件 | 核心职责 | 产物 |
|------|------|---------|------|
| 总指挥 | `orchestrator.py` | 状态机驱动、串行调度、产物轮询、Schema 校验、fallback 决策 | - |
| CLI入口 | `entry.py` | 交易日检查、`--input`/`--smoke` 参数解析、调用 orchestrator | - |
| 宏观分析 | `macro_analyst/service.py` | 采集指数实时快照/量比/两融余额，输出宏观评级、仓位系数、牛熊概率 | `macro_*.json` |
| 板块扫描 | `sector_scout/service.py` | 五维评分（涨幅/量比/资金/启动/上涨比例）筛选强势板块，过滤过热 | `sector_*.json` |
| 个股筛选 | `stock_picker/service.py` | A/B轨分桶、MA排列/量比/位置评分、基本面+周期门、综合评分 | `stock_*.json` |
| 风险审核 | `stock_reviewer/service.py` | Stage1硬性淘汰（H1-H4）+ 软性降级（S1-S4）、Stage2 V4波动率审计 | `review_*.json` |
| 回测修正 | `backtest_feedback/service.py` | 跟踪推荐状态机（active→hit_target/hit_stop_loss/timed_out）、生成修正参数 | `feedback_*.json` |
| 快照构建 | `daily_analysis_pipeline.py` | 聚合四大模块、仓位计算、反馈修正应用、HTML/PDF渲染 | `{date}.json` + 报告 |
| 策略引擎 | `ultimate_strategy.py` | MacroFilter/IndustryGate/StockSelector/RiskAuditor 四大策略器 | - |
| 基本面 | `fundamental.py` | PE/PB/ROE/质量评分/现金流/利润市值测算（1/3/5年） | - |
| 政策预期 | `policy_expectation.py` | gov.cn 语义抓取、事件标准化、预期差分级、日度政策信号 | - |
| 交易日历 | `trading_calendar.py` | 全项目唯一交易日判断权威、日期归一化 | - |

> 📄 各模块详细数据流、输入输出格式、降级策略见：`data/summary/stockai-architecture-and-gaps.md#二关键模块与职责`

---

## 四、数据流关键规则（不可违反）

1. **产物键名统一**：`macro_rating` 已统一为 `rating`（与 MACRO_SCHEMA 一致）
2. **日期统一入口**：`analysis/trading_calendar.py` 是全项目唯一交易日权威
3. **数据安全转换**：所有模块内联定义 `_safe_float`，DataFrame 列名用 `_match_column(df, keywords)`
4. **四级数据降级**：akshare(1-2秒间隔,3次指数退避) → Playwright → SearchWeb → AI模型直接问答（最终兜底，需标注 confidence: low）
5. **魔法值提取规范**：新模块必须在顶部定义常量区（参考 `sector_scout/service.py` 模式）
6. **禁止引用已删除目录**：`trading/`、`data/`（旧缓存）、`agents/backtest_feedback_agent.py`、`run_backtest.py`、`STRATEGY_MAINLINES.md`
7. **数据缺失标注**：`data_gaps` 数组强制记录，禁止兜底伪造
8. **双轨同步**：修改 `.kimi/` 后必须同步 `.github/` 对应文件

---

## 五、已知缺陷与架构债务（执行前必读）

> 📄 完整缺陷分析（含详细影响评估、修复方向、优先级建议）见：
> **`data/summary/stockai-architecture-and-gaps.md#三缺陷和不足`**

### 🔴 P0 — 直接影响正确性的 Bug

| # | 文件 | 问题 | 影响 |
|---|------|------|------|
| ~~1~~ ✅ | ~~`sector_scout/service.py`~~ | ~~`SCORE_WEIGHTS` 定义五维各 0.20，实际计算权重为 0.20/0.25/0.25/0.20/0.10~~ | ~~已修复：对齐定义与实际，使用常量引用替代硬编码~~ |
| ~~2~~ ✅ | ~~`stock_reviewer/service.py`~~ | ~~`last_accelerating = fund_flow_5d[-1] < fund_flow_5d[-2] < 0`~~ | ~~已修复：拆分为两个独立判断并添加注释~~ |
| ~~3~~ ✅ | ~~`stock_picker/service.py`~~ | ~~`sector_gain_today` 和 `sector_started_days` 参数传入后立即 `del`，未实际使用~~ | ~~已修复：从签名中移除死参数，清理无用代码~~ |

### 🟠 P1 — 可维护性与排查效率

| # | 文件 | 问题 | 影响 |
|---|------|------|------|
| ~~4~~ ✅ | ~~`orchestrator.py`~~ | ~~`run_agent()` 子进程 stdout/stderr 重定向到 `DEVNULL`~~ | ~~已修复：改为 PIPE + 后台线程写入 `data/logs/orchestrator_subprocess/`~~ |
| ~~5~~ ✅ | ~~`orchestrator.py`~~ | ~~各 stage 的 `except Exception` 捕获过宽~~ | ~~已修复：拆分为预期异常+安全网两层捕获~~ |
| 6 | `daily_analysis_pipeline.py` | `build_daily_analysis_snapshot()` 是约 150 行"大函数" | 宏观/周期/信号/风控全部内联，难以测试复用 |
| ~~7~~ ✅ | ~~`macro_analyst/service.py`~~ | ~~`_rating_from_alpha` 阈值 0.75/0.35 硬编码；`lookback_days + 8`~~ | ~~已修复：提取为 `RATING_BULLISH_THRESHOLD`/`RATING_BEARISH_THRESHOLD`/`MARGIN_LOOKBACK_EXTRA`~~ |
| ~~8~~ ✅ | ~~`macro_analyst/service.py`~~ | ~~`context` 参数在采集函数中被传入但内部统一传 `None`~~ | ~~已修复：三个 collect_* 函数增加 context 参数并向下传递~~ |
| ~~9~~ ✅ | ~~`stock_picker/service.py`~~ | ~~`margin_trend` 和 `fund_flow_5d` 固定为 `0`/`None`~~ | ~~已修复：添加 `_load_margin_trend`/`_load_fund_flow_5d` 函数动态获取，失败记录 data_gap~~ |
| ~~10~~ ✅ | ~~`stock_reviewer/service.py`~~ | ~~`_RiskControllerFallback` 仅为占位符~~ | ~~已修复：添加 `audit_candidate` 方法，实现止损/过热/基本面风险检查与仓位建议~~ |

### 🟡 P2 — 功能缺失与架构债务

| # | 文件/模块 | 问题 | 影响 |
|---|----------|------|------|
| 11 | `orchestrator.py` | 回测反馈闭环标记为 **"按需挂载"**，非每日自动执行 | 策略修正参数可能长期不更新 |
| 12 | `orchestrator.py` | reviewer 全部淘汰时直接输出空标的，**不回滚 picker** | 选股与审核无反馈调节 |
| ~~13~~ ✅ | ~~`macro_analyst/service.py`~~ | ~~`build_macro_snapshot` 的 `data_gaps` 字段~~ | ~~已修复：自动收集 index/volume/margin/key_drivers/key_risks 缺失~~ |
| 14 | `daily_analysis_pipeline.py` | `_export_pdf_report()` 在浏览器未找到时**静默失败**，无替代方案 | PDF 可能无法生成 |
| ~~15~~ ✅ | ~~`.kimi/agents/*.yaml`~~ | ~~业务 Agent 未配置 `exclude_tools`~~ | ~~已修复：移除 Agent/EnterPlanMode/ExitPlanMode，精简为 10 个核心工具~~ |
| ~~16~~ ✅ | ~~`backtest_feedback/service.py`~~ | ~~`daily_tracking` 中间缺失价格数据后不会回填~~ | ~~已修复：缺失时即时重试+循环结束后回填步骤~~ |
| ~~17~~ ✅ | ~~`backtest_feedback/service.py`~~ | ~~`focus_hit` 仅判断 `avg_focus_return_pct > 0`~~ | ~~已修复：增加方向预期对比，与 `market_hit` 逻辑一致~~ |

### 🟢 P3 — 遗留与文档债务

| # | 文件/模块 | 问题 |
|---|----------|------|
| ~~18~~ ✅ | ~~`analysis/fundamental.py`~~ | ~~`industry_avg_pe = 20` 固定为通用行业中枢~~ | ~~已修复：添加 `_fetch_industry_pe` 按申万行业动态获取，失败 fallback 到 20~~ |
| 19 | `analysis/policy_expectation.py` | `MANUAL_POLICY_EVENT_PATH` 指向已标记删除的 `data/policy_events_manual.csv` |
| 20 | `.github/process/` | `agent-logging-policy.md` 仍引用旧路径 `.github/process/log/...` |
| 21 | `data/summary/current.md` | math-doc-team 数学专家文档 **§8-§13 待续** |
| 22 | `.github/process/summary/` | `multi-agent-orchestration-plan-v1.md` **待审核**（7 项待决策 + 6 步行动计划） |

### ⚪ P4 — 运行期高频痛点（已降级保护）

| 错误键 | 次数 | 最近日期 | 根因 |
|--------|------|---------|------|
| `stock_picker.price_history_fetch_failed` | **43** | 2026-05-10 | akshare → 东方财富网络波动 |
| `stock_picker.sector_constituents_fetch_failed` | **15** | 2026-04-30 | 同上 |
| `stock_reviewer.fund_flow_fetch_failed` | **6** | 2026-05-10 | 同上 |
| `stock_reviewer.news_fetch_failed` | **5** | 2026-04-30 | 同上 |

> 已有降级策略（单股/单板块跳过，不中断主流程），但高频失败导致大量候选被跳过，输出质量下降。

---

## 六、未完成的功能清单

### 已完成（本轮修复）

- ~~Agent YAML 工具集精简~~ ✅ — 已移除 `Agent`/`EnterPlanMode`/`ExitPlanMode`，精简为 10 个核心工具
- ~~reviewer 阻断反向传播自动化~~ ✅ — 新增 `_write_picker_feedback()`/`_load_picker_feedback()`，淘汰率>80%时提示放宽阈值
- ~~回测反馈闭环每日自动挂载~~ ✅ — 代码中已是无条件触发（`run_report_stage` 末尾自动调用）
- ~~data_gaps 数据缺失标注机制真正落地~~ ✅ — `macro_analyst` 已实现 gaps 收集，其他 service 待扩展
- ~~PDF 导出降级方案~~ ✅ — 新增 Playwright Python 降级路径（`sync_playwright`）
- ~~sector_scout 权重定义与实际计算对齐~~ ✅ — `SCORE_WEIGHTS` 已对齐，计算改用常量引用
- ~~stock_reviewer fund_flow 比较逻辑修复~~ ✅ — 拆分为两个独立判断并添加注释

### 仍待完成（已纳入 Todo List 跟踪）

1. **math-doc-team 数学专家文档续写**（§8-§13）— 需用户启动团队后续写
2. **multi-agent-orchestration-plan-v1.md 审核与落地**（7 项待决策）— 需用户确认串行/并行等决策
3. **browser_scraper 集成到各 service** — 代码层将 `browser_scraper.py` 嵌入 macro/sector/picker/reviewer 的 akshare fallback 链

### 已完成（本轮及后续）

- ~~同花顺数据接口调研~~ ✅ — 结论：Kimi Code CLI 代码中**无**同花顺 iFinD MCP 工具；该功能在 Kimi **聊天应用**中（需会员 49~699 元/月），与 CLI 无关
- ~~Playwright 抓取模块~~ ✅ — `agent_runtime/browser_scraper.py` 已创建，支持东方财富 K线/板块/公告 API
- ~~Playwright Chromium 浏览器~~ ✅ — 已安装（`.venv` 环境）
- ~~AI 问答兜底策略~~ ✅ — 全部 4 个业务 Agent prompt 已增加第四级降级：`akshare → Playwright → SearchWeb → AI 模型直接问答`；各 Agent 有明确的兜底使用边界与保守处理规则

> 📄 优先级排序与行动建议见：`data/summary/stockai-architecture-and-gaps.md#五优先级建议`

---

## 七、过程文件机制（防上下文爆炸）

| 层级 | 路径 | 用途 | 保留策略 |
|------|------|------|---------|
| current | `data/summary/current.md` | 当前有效状态索引 | 只保留最新 |
| summary | `data/summary/*.md` | 短事实/短结论卡片 | 长期保留 |
| log | `data/logs/` | 时间、动作、结果、影响 | 保留 30 天 |
| tmp | `data/tmp/` | 进行中任务 | 保留 1 天 |
| state | `data/state/` | 状态机持久化 | 保留 2 天 |
| products | `data/products/` | Agent 产物 | 保留 2 天 |
| inputs | `data/inputs/` | Agent 输入上下文 | 保留 1 天 |
| progress | `data/progress/` | 进度监控（JSON+Markdown） | 保留 2 天 |

> 旧路径 `.github/process/` 已冻结为只读参考，新数据全部写入 `data/`。
> 📄 过程文件清理规则见：`data/summary/RULES.md`

---

## 八、Agent 任务前检查清单

- [ ] 已阅读本文档（灵魂骨架）
- [ ] 已阅读 `.kimi/skills/workflow-discipline/SKILL.md`（先调研→再规划→后执行）
- [ ] 已阅读 `data/summary/current.md`（当前过程状态）
- [ ] **如要修改代码**：先读 `data/summary/stockai-architecture-and-gaps.md`（详细缺陷分析，避免踩坑）
- [ ] 检查目标文件顶部是否已有常量定义区，遵循已有风格
- [ ] 修改后同步更新双轨（`.github/` ↔ `.kimi/`）
