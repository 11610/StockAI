# StockAI 项目 — 当前方案框架与缺陷分析

> 本文档是项目当前架构、已完成工作、已知缺陷和未完成功能的基线快照。
> 更新日期：2026-05-10
> 用途：供 AI Agent 每次执行任务前阅读，快速理解项目现状与边界。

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
```

**核心设计哲学**：Agent 优先、本地 fallback、强制合规、多层降级。

---

## 二、已完成的核心工作

| 类别 | 已完成项 |
|------|---------|
| **架构** | 强制模式 B 独占（删除模式 A）、串行执行、文件原子写入、进程存活检测（3 秒 poll） |
| **产物** | 4 个产物统一写入 `data/products/`、Schema 校验接入、产物保留 2 天自动清理 |
| **Pipeline** | `build_snapshot_from_products()` 优先组装、回测修正闭环（orchestrator 内统一触发） |
| **Agent Prompt** | 6 步强制流程 + 三级数据降级（akshare → Playwright → SearchWeb） |
| **合规** | ProcessContext 强制（picker/reviewer）、工作流纪律持久化、错误 3 次固化 |
| **代码质量** | urlopen 资源泄漏修复、trading.* fallback 移除、魔法值提取（sector_scout/picker/reviewer/pipeline） |
| **CLI** | `--input` 参数透传、`--smoke` 快速检查、交易日自动切换 |
| **文档** | 双轨同步（Copilot/Kimi）、current.md 迁移、workflow-discipline Skill |

---

## 三、缺陷和不足

### 🔴 P0 — 直接影响正确性的 Bug

| # | 文件 | 问题 | 影响 |
|---|------|------|------|
| 1 | `sector_scout/service.py` | `SCORE_WEIGHTS` 定义五维各 **0.20**，但实际计算权重为 **0.20/0.25/0.25/0.20/0.10** | 板块评分公式与文档不一致，可能导致评分偏差 |
| 2 | `stock_reviewer/service.py` | `last_accelerating = fund_flow_5d[-1] < fund_flow_5d[-2] < 0` 中 `fund_flow_5d[-2] < 0` 返回 `bool`，随后与 float 比较 | 资金流向加速流出检测逻辑非预期，可能漏判或误判 H4 |
| 3 | `stock_picker/service.py` | `sector_gain_today` 和 `sector_started_days` 参数传入后立即 `del`，未实际使用 | 参数形同虚设，调用方传递的值被忽略 |

### 🟠 P1 — 可维护性与排查效率

| # | 文件 | 问题 | 影响 |
|---|------|------|------|
| 4 | `orchestrator.py` | `run_agent()` 子进程 stdout/stderr 重定向到 `DEVNULL` | Agent 崩溃或异常时无日志可查，排查困难 |
| 5 | `orchestrator.py` | 各 stage 的 `except Exception` 捕获过宽，任何异常都静默 fallback | 可能掩盖系统性错误（如 Schema 变更、akshare 接口大规模变更） |
| 6 | `daily_analysis_pipeline.py` | `build_daily_analysis_snapshot()` 是约 150 行的"大函数" | 宏观/周期/信号/风控聚合逻辑全部内联，难以单元测试和复用 |
| 7 | `macro_analyst/service.py` | `_rating_from_alpha` 阈值 **0.75/0.35** 仍为硬编码；`lookback_days + 8` 的 `+8` 无注释说明 | 魔法值未完全提取，补偿逻辑原因不明 |
| 8 | `macro_analyst/service.py` | `context` 参数在采集函数中被传入但内部统一传 `None` | 错误日志系统未实际利用 |
| 9 | `stock_picker/service.py` | `_build_candidate_result` 中 `margin_trend` 和 `fund_flow_5d` 固定为 `0`/`None`；`news_text` 固定为空字符串 | 部分维度数据缺失，但未在 `data_gaps` 中标注 |
| 10 | `stock_reviewer/service.py` | `_RiskControllerFallback` 仅为占位符，**无实际风控逻辑** | `trading/risk_control.py` 已移除，但 fallback 类返回空列表，风控审核名存实亡 |

### 🟡 P2 — 功能缺失与架构债务

| # | 文件/模块 | 问题 | 影响 |
|---|----------|------|------|
| 11 | `orchestrator.py` | 回测反馈闭环标记为 **"按需挂载"**，非每日自动执行 | 策略修正参数可能长期不更新，反馈闭环未真正闭环 |
| 12 | `orchestrator.py` | reviewer 全部淘汰时，Lead 直接输出空标的，**不回滚 picker** | 选股与审核之间无反馈调节，picker 的淘汰标准无法自适应 |
| 13 | `macro_analyst/service.py` | `build_macro_snapshot` 的 `data_gaps` 字段始终为 `[]` | "数据缺失标注"机制未真正落地，合规要求未满足 |
| 14 | `daily_analysis_pipeline.py` | `_export_pdf_report()` 在浏览器未找到时**静默失败**，无替代方案 | PDF 报告可能无法生成，且无降级路径（如 WeasyPrint、Playwright） |
| 15 | `.kimi/agents/*.yaml` | 业务 Agent **未配置 `exclude_tools`**，保留完整工具集 | 子 Agent 可能误用 `Agent` 工具自调度，导致上下文爆炸或死循环 |
| 16 | `backtest_feedback/service.py` | `daily_tracking` 达到终端状态后 `break`，中间某天缺失价格数据后**不会回填** | 跟踪记录不完整，影响回测统计准确性 |
| 17 | `backtest_feedback/service.py` | `_evaluate_snapshots` 的 `focus_hit` 仅判断 `avg_focus_return_pct > 0`，未考虑**方向预期** | 可能将下跌中的反弹误判为命中 |

### 🟢 P3 — 遗留与文档债务

| # | 文件/模块 | 问题 | 影响 |
|---|----------|------|------|
| 18 | `analysis/fundamental.py` | `industry_avg_pe = 20` 固定为通用行业中枢 | 不同行业 PE 中枢差异大，估值评分可能失真 |
| 19 | `analysis/policy_expectation.py` | `MANUAL_POLICY_EVENT_PATH` 指向 `data/policy_events_manual.csv`，但 `data/` 目录已被标记为已删除 | 路径冲突，虽有过滤保护但属于遗留兼容代码 |
| 20 | `.github/process/` | `agent-logging-policy.md` 仍引用旧路径 `.github/process/log/...` | 过程文件路径迁移未完全同步 |
| 21 | `data/summary/current.md` | `math-doc-team` 数学专家文档 **§8-§13 待续** | 数学模型审核文档不完整 |
| 22 | `.github/process/summary/` | `multi-agent-orchestration-plan-v1.md` **待审核**（7 项待决策 + 6 步行动计划） | V1.0 编排方案未正式落地 |

### ⚪ P4 — 运行期高频痛点（已降级保护）

| 错误键 | 次数 | 最近日期 | 根因 |
|--------|------|---------|------|
| `stock_picker.price_history_fetch_failed` | **43** | 2026-05-10 | akshare → 东方财富网络波动 |
| `stock_picker.sector_constituents_fetch_failed` | **15** | 2026-04-30 | 同上 |
| `stock_reviewer.fund_flow_fetch_failed` | **6** | 2026-05-10 | 同上 |
| `stock_reviewer.news_fetch_failed` | **5** | 2026-04-30 | 同上 |

> 当前已有降级策略（单股/单板块跳过，不中断主流程），但高频失败导致大量候选被跳过，输出质量下降。

---

## 四、未完成的功能清单

1. **math-doc-team 数学专家文档续写**（§8-§13）
2. **multi-agent-orchestration-plan-v1.md 审核与落地**（7 项待决策）
3. **Agent YAML 工具集精简**（配置 `exclude_tools`）
4. **reviewer 阻断反向传播自动化**（全部淘汰时回滚 picker 参数）
5. **回测反馈闭环每日自动挂载**（移除"按需"改为强制）
6. **data_gaps 数据缺失标注机制真正落地**（各 service 在数据缺失时写入）
7. **PDF 导出降级方案**（WeasyPrint / Playwright 替代 headless Chrome）
8. **sector_scout 权重定义与实际计算对齐**
9. **stock_reviewer fund_flow 比较逻辑修复**

---

## 五、优先级建议

| 优先级 | 行动项 | 原因 |
|--------|--------|------|
| **立即** | 修复 sector_scout 权重不一致 bug | 直接影响板块评分正确性 |
| **立即** | 修复 stock_reviewer fund_flow 比较逻辑 bug | 直接影响 H4 硬性淘汰判定 |
| **本周** | 为 orchestrator 子进程添加日志输出（文件而非 DEVNULL） | 43 次 price_history 失败无法排查根因 |
| **本周** | 提取 macro_analyst 剩余魔法值；注释 `+8` 补偿逻辑 | 可维护性 |
| **本月** | 将回测反馈从"按需挂载"改为每日自动执行 | 闭环才能真正生效 |
| **本月** | 实现 data_gaps 标注机制；修复 stock_picker 中未使用的参数 | 合规要求 |
| **下月** | Agent YAML 精简工具集；reviewer 阻断反向传播 | 架构健壮性 |
| **待规划** | math-doc 续写、V1.0 方案审核、PDF 降级方案 | 文档与长期架构债务 |

---

## 六、Agent 任务前必读检查清单

当你（AI Agent）开始处理本项目任务时，请确认：

- [ ] 已阅读 `data/summary/current.md` 了解当前状态
- [ ] 已阅读本文档了解已知缺陷（避免重复踩坑）
- [ ] 已阅读 `AGENTS.md` 了解仓库事实与禁止引用项
- [ ] 已阅读 `.kimi/skills/project-rules/SKILL.md` 了解开发规范
- [ ] 如需修改代码，先检查该文件顶部是否已有常量定义区，遵循已有风格
- [ ] 修改后同步更新双轨文档（`.github/` 与 `.kimi/` 同时更新）
