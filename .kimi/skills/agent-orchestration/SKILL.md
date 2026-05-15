---
name: agent-orchestration
description: "7个Agent的调度规范、上下文传递标准、最小阅读路径和过程文件机制。Use when: 总指挥调度子Agent、新会话启动、跨Agent传递上下文、组织多轮审稿、管理过程文件。"
---

# Agent 调度规范与上下文传递标准

## 一、7 个 Agent 职责速查

| Agent | 文件 | 核心职责 | 每日必跑 |
|-------|------|---------|---------|
| **总指挥** | `stock-daily-router.agent.md` | 编排宏观→板块→个股→审核→快照→回测，只做路由不替代分析 | ✅ |
| **宏观分析师** | `stock-macro-analyst.agent.md` | PPI/CPI/PMI/社融/M2/美联储/两融，输出评级+仓位系数 | ✅ |
| **板块侦察员** | `stock-sector-scout.agent.md` | 扫描强势板块，评估持续性，过滤过热 | ✅ |
| **个股筛选员** | `stock-picker.agent.md` | A/B轨候选分桶，技术面+基本面+估值锚测算 | ✅ |
| **风险审核员** | `stock-reviewer.agent.md` | 逐只审核：新闻/两融/跌停/量价背离 | ✅ |
| **回测修正员** | `backtest-feedback.agent.md` | 跟踪推荐表现，输出修正参数 | 按需 |
| **数学建模专家** | `stock-math-model-expert.agent.md` | 审核模型/参数/权重/统计检验 | 仅审稿时 |

## 二、单主线工作流（固定顺序，六终端独立CLI进程）

```
总指挥启动（当前会话）
  ├── 1. 执行编排脚本（Shell: python run_daily_commander.py）
  │      └── orchestrator 内部通过 subprocess.Popen 串行启动：
  │          ├── 1a. 宏观分析师（独立Kimi CLI进程）
  │          ├── 1b. 板块侦察员（独立Kimi CLI进程）
  │          ├── 1c. 个股筛选员（独立Kimi CLI进程）
  │          ├── 1d. 审核专家（独立Kimi CLI进程）
  │          └── 1e. 回测修正Agent（独立Kimi CLI进程）
  ├── 2. 总指挥亲自读取产物（ReadFile）
  └── 3. 总指挥亲自深度汇总，输出高质量日报
```

**关键约束**：
- 总指挥**只做路由、读取产物、深度汇总**，不替代下游做具体分析
- **绝对禁止**使用 `Agent` 工具派遣子Agent，必须使用 `Shell` 启动独立 `kimi --agent-file` 进程
- A/B 轨只是 `stock_picker` 内部候选分桶，**不是项目双主线**
- 数学建模专家**不属于每日 live 主链路**，仅在用户要求"模型参数确认/权重确认/数学审核"时由总指挥通过 `Shell` 启动独立进程

## 三、上下文传递标准

### 跨 Agent 必须传递的字段

```json
{
  "macro_rating": "偏多|中性|偏空",
  "position_scale": 0.8,
  "emotion_stage": "hot|overheat|ebb|stabilize",
  "focus_sectors": ["半导体", "电池"],
  "focus_codes": ["002466", "002460"],
  "analysis_date": "2026-05-07",
  "market_bias": "bullish|neutral|bearish"
}
```

### 总指挥汇总输出的固定结构

日报必须包含以下区块（见 `stock-daily-router.agent.md` 的完整模板）：

1. 宏观环境（评级 + 仓位系数 + 关键指标）
2. 情绪周期（阶段 + 涨停跌停 + 操作建议）
3. 牛熊概率（3~6个月结构性牛市/震荡/熊市概率区间）
4. 强势板块（名称、涨幅、启动阶段、量能、题材）
5. 精选个股（A轨 + B轨，含评分、周期定位、估值锚、止损位）
6. 被淘汰标的及原因
7. 今日风险提示
8. 赔率总览
9. 操作建议（实际仓位 = 宏观仓位系数 × 审核降级系数）
10. 投资纪律提醒

## 四、Agent 最小阅读路径

新会话按此顺序读取，**不要跳过**：

1. `AGENTS.md` — 仓库事实、入口优先级、禁止引用项
2. 当前触发的 `.github/agents/*.agent.md` — 角色任务与输出契约
3. `.github/AGENT_CONTEXT.md` — 阅读顺序、单主线流程、运行目录
4. `data/summary/current.md` — 当前仓库状态、最近决策、优先回看索引
5. 对应 `agent_runtime/<role>/README.md` 与主脚本
6. **仅当 current 或 summary 指向某段历史时**，再回读 `data/logs/`

## 五、过程文件机制

### 文件层级与用途

| 目录 | 用途 | 规则 |
|------|------|------|
| `data/summary/current.md` | 当前有效状态 | 只保留最新，必须含 summary/log 索引 |
| `data/summary/` | 短事实/短结论/短索引 | 同一主题只保留一张当前有效卡片 |
| `data/logs/` | 时间、动作、结果、影响 | 按索引回读，不堆原始长输出 |
| `data/logs/stock_decision_traces/` | 个股筛选与审核的结构化推理日志 | JSONL 格式 |
| `data/logs/errors/` | 错误事件与重复错误累计 | 同键 3 次后触发 playbook |
| `data/tmp/` | 进行中任务 | 完成后必须升级、记录或删除 |

### 错误累计规则

- 同一错误键在错误日志中累计达到 **3 次**后
- 固定处理流程以 `data/summary/repeated-error-playbook.md` 为准
- 后续 Agent **不再重复原失败路径**

## 六、调度命令参考

```text
# 总指挥触发每日分析
/run_daily_commander --smoke          # 冒烟检查
/run_daily_commander --no-save        # 不保存快照

# 回测修正
/run_backtest_feedback_agent --evaluate-only --limit 30 --lookahead 1,3,5,10

# 斜杠命令（VS Code 聊天内）
/skill:workflow-discipline              # 加载工作流纪律规范（先调研→再规划→后执行）
/skill:stock-analysis                    # 加载股票分析领域知识
/skill:project-rules                     # 加载项目开发规范
/skill:backtest-workflow                 # 加载回测修正流程
/skill:akshare-debug                     # 加载 akshare 排查手册
/skill:agent-orchestration               # 加载 Agent 调度规范
```

## 七、注意事项

- **不要引用已删除目录**：`trading/`、`data/`、`agents/backtest_feedback_agent.py`、`run_backtest.py`、`STRATEGY_MAINLINES.md`
- **不要把 main.py 写成聊天主入口**：聊天主入口固定为 `stock-daily-router.agent.md`
- **回测脚本定位**：`backtest/backtest_policy_expectation.py` 是研究/校验脚本，不是每日 live 主链路
- **修改文件后同步更新 AGENTS.md**：保持文档与代码一致
- **日期处理统一入口**：`analysis/trading_calendar.py`，禁止混比 `pandas.Timestamp` 和 `datetime.date`
