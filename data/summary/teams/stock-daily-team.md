# stock-daily-team 团队配置

- 创建日期:2026-05-10
- 适用任务:每日 A 股行情分析全流水线(宏观 → 板块 → 个股 → 审核 → 快照 →(可选)回测反馈)
- 与 `stock-daily-router.agent.md` 中的"工作流程"一一对应,Team Lead 模式下用 Agent Teams 协议替代原 `agent/runSubagent` 调度

## 目标

让宏观分析师、板块发现、选股、审核、回测反馈在独立上下文中按流水线顺序协作,产出每日日报与可回测的快照,并在 reviewer 触发降级/淘汰时把信号反向传播到 picker。

## 成员

- **Lead**: `stock-daily-router`(每日行情分析总指挥)
  - 职责:解析触发词、按流水线派任务、收集 5 个成员输出、组装 V4.0 日报模板、保存快照、触发(可选)回测反馈
  - **不替代**任何 teammate 自己做分析;只做编排和最终格式化
  - 决策权:最终日报的呈现格式与 5 项 todo 进度
- **Teammate-1: macro-analyst**(对应 `stock-macro-analyst.agent.md`)
  - 职责:宏观评级 / 仓位系数 / 牛熊概率 / 情绪阶段 / 关键驱动 / 关键风险
  - 决策权:对宏观结论(评级、仓位、概率区间)有最终署名
- **Teammate-2: sector-scout**(对应 `stock-sector-scout.agent.md`)
  - 职责:基于宏观结论筛选 3~5 个强势板块,给出涨幅 / 量能 / 持续性评级 / 启动阶段 / 接盘风险
  - 决策权:板块入选/排除的最终判断;启动 ≥5 天的板块直接踢出
- **Teammate-3: stock-picker**(对应 `stock-picker.agent.md`)
  - 职责:在推荐板块内做技术面 + 财报 + 估值锚 + A/B 轨分类,产出候选股清单
  - 决策权:估值锚口径(1/3/5 年净利与目标市值)的最终署名
- **Teammate-4: stock-reviewer**(对应 `stock-reviewer.agent.md`)
  - 职责:逐只候选股做风险审核(新闻、两融净偿还、跌停、量价背离),输出通过/降级/淘汰
  - 决策权:**对最终入选标的有否决权**;reviewer 降级会触发仓位系数二次衰减
- **Teammate-5: backtest-feedback**(对应 `backtest-feedback.agent.md`)
  - 职责:读取历史快照 + 跟踪推荐表现 + 失败归因,产出修正建议
  - 决策权:对 picker/reviewer 历史表现的评分;**仅在用户明示或日报闭环时调用**,不进入主流水线

## 共享工作区

- **流水线产出区(主)**:`D:\StockAI\backtest\results\daily_analysis\`
  - `{YYYY-MM-DD}.json` — 当日快照(`save_snapshot()` 自动写)
  - `{YYYY-MM-DD}-report.html` / `.pdf` — 自动导出
  - `latest.json` / `latest-report.html` / `latest-report.pdf` — 最新软链
- **回测反馈产出区**:`D:\StockAI\backtest\results\daily_feedback\`
- **协作讨论工作区(临时)**:`D:\StockAI\.github\process\tmp\stock-daily-team\`
  - `tasks.md` — 当日运行时任务清单与状态
  - `macro-output.md` — Teammate-1 输出(供 sector-scout/picker 引用)
  - `sector-output.md` — Teammate-2 输出
  - `picker-output.md` — Teammate-3 输出
  - `reviewer-output.md` — Teammate-4 输出(含降级/淘汰决议)
  - `feedback-output.md` — Teammate-5 输出(可选)
- **写权限**:全成员
- **读权限**:全成员
- **过期清理**:每日快照落盘成功后,Lead 把 `tmp/stock-daily-team/*.md` 归档到当日 log,清空工作区

## 任务清单(协议骨架)

| ID | 任务 | Handler | 依赖 | 状态 |
|---|---|---|---|---|
| D01 | 交易日校验 + 五项 todo 初始化 | Lead | — | pending |
| D02 | 宏观环境分析 → `macro-output.md`(评级/仓位/牛熊概率/情绪阶段) | macro-analyst | D01 | pending |
| D03 | 板块发现 → `sector-output.md`(3~5 板块 + 启动阶段 + 接盘排除) | sector-scout | D02 | pending |
| D04 | 个股寻找 → `picker-output.md`(候选股 + A/B 轨 + 估值锚 + 入场逻辑) | stock-picker | D02, D03 | pending |
| D05 | 风险审核 → `reviewer-output.md`(通过/降级/淘汰 + 仓位衰减系数) | stock-reviewer | D04 | pending |
| D06 | 快照落盘 + HTML/PDF 导出(`pipeline.save_snapshot()`) | Lead | D02-D05 | pending |
| D07 | V4.0 日报组装与输出(用 `stock-daily-router.agent.md` 的"日报输出格式") | Lead | D06 | pending |
| D08 | (可选)回测反馈 → `feedback-output.md`(命中率/失败归因/参数修正) | backtest-feedback | D06 | optional |
| D09 | tmp 工作区归档到 `process/log/{YYYY-MM-DD}-daily-team.md`,清空 tmp | Lead | D07 | pending |

## 流程图(简化)

```
[Lead D01] 交易日校验
   ↓
[macro-analyst D02] 写 macro-output.md
   ↓
[sector-scout D03] 读 macro-output.md → 写 sector-output.md
   ↓
[stock-picker D04] 读 macro+sector → 写 picker-output.md
   ↓
[stock-reviewer D05] 读 picker-output.md → 写 reviewer-output.md
   ↓ (若 reviewer 全部淘汰 → Lead 输出"今日无推荐标的"并中止)
[Lead D06] 调 pipeline.save_snapshot() → 自动导出 HTML/PDF
   ↓
[Lead D07] 组装 V4.0 日报 → 输出给用户
   ↓ (可选)
[backtest-feedback D08] 读快照 → 写 feedback-output.md
   ↓
[Lead D09] tmp 归档 + 清空
```

## 终止条件

- **正常收敛**:D07 输出日报后流程结束;D08 为可选闭环步骤
- **早停**:
  - D02 宏观数据全部失败 → 仓位系数 fallback 0.3,标注"❗ 宏观数据获取失败",继续 D03-D07
  - D03 所有板块启动阶段 ≥5 天 → 输出"今日无合适入场板块,建议观望",**跳过 D04-D05**,直接 D06 落盘空快照
  - D05 reviewer 全部淘汰 → 输出"今日无推荐标的",**不强行推荐**,继续 D06 落盘
- **超时**:单成员 30 分钟无输出视为卡住,Lead 介入

## 文件锁

- 同一时间只允许一个成员写各自的 `<member>-output.md`
- 修改前在 `tmp/stock-daily-team/.lock-<member-name>` 写入时间戳,完成后立即删除
- 流水线天然顺序执行,锁主要防止重派遣造成的并发覆盖
- 快照 JSON(`{YYYY-MM-DD}.json`)只允许 Lead 在 D06 写入

## 失败处理

1. **某 Teammate 子代理未返回结果** → Lead 在日报对应板块标注"数据获取失败"并跳过
2. **akshare 接口报错** → 提示用户 `pip install akshare --upgrade`,降级到上一交易日数据
3. **D03 板块全部高危** → 输出"今日无合适入场板块,建议观望",中止 D04-D05
4. **D05 reviewer 全部淘汰** → 输出"今日无推荐标的",**不强行推荐**
5. **快照保存失败** → Lead 在日报中标注"快照未落盘",并把 5 个 `<member>-output.md` 完整保留到 `process/log/{date}-daily-team-failed.md`

## 启动指令(供 Lead 在新会话中复用)

### Claude Code(实验功能开启后)

```
Create an agent team named "stock-daily-team" with 5 teammates:
- macro-analyst: 宏观分析师。读 .github/agents/stock-macro-analyst.agent.md 与
  .kimi/prompts/stock-macro-analyst.md 作为角色定义。
- sector-scout: 板块发现。读 .github/agents/stock-sector-scout.agent.md 与
  .kimi/prompts/stock-sector-scout.md 作为角色定义。
- stock-picker: 选股。读 .github/agents/stock-picker.agent.md 与
  .kimi/prompts/stock-picker.md 作为角色定义。
- stock-reviewer: 风险审核。读 .github/agents/stock-reviewer.agent.md 与
  .kimi/prompts/stock-reviewer.md 作为角色定义。
- backtest-feedback: 回测反馈(可选,默认 idle)。读 .github/agents/backtest-feedback.agent.md
  与 .kimi/prompts/backtest-feedback.md 作为角色定义。

任务清单见 .github/process/summary/teams/stock-daily-team.md 第"任务清单"节(D01-D09)。
共享工作区见同文件第"共享工作区"节。
按 .github/process/summary/agent-teams-protocol.md 第 §3 协议运行。

Lead 角色按 stock-daily-router.agent.md 工作流程执行;遇到"完善审核稿/数学专家"
关键词时切到 math-doc-team。
```

### Kimi 模拟版

```
触发 stock-daily-router,告诉它:
"按 .github/process/summary/teams/stock-daily-team.md 协议,模拟 Agent Teams 流程。
你作为 Lead,用 Agent 工具循环调度 5 个 teammate 完成 D01-D09。
每个 teammate 输出后写到 tmp/stock-daily-team/<member>-output.md,
你读完后再派下一个 teammate。"
```

## 与 math-doc-team 的关系

- **触发条件**:Lead 收到"完善审核稿/确认模型参数权重/逐项批判/多轮讨论"等关键词时,**切到 math-doc-team**,**不**走 stock-daily-team 主流水线
- **共享成员**:macro-analyst 在 math-doc-team 中扮演 macro-critic 角色;math-model-expert 不在 stock-daily-team 主流水线
- **隔离原则**:两个 team 不共享 tmp 工作区,各自有独立任务清单

## 局限

1. backtest-feedback 严格意义上是离线分析,放在 stock-daily-team 内是"按需挂载"模式;若日常重度使用,可后续拆出独立 backtest-loop-team
2. Lead 是 stock-daily-router,**不可同时**作为另一个 team 的 Lead(Agent Teams 单 Lead 约束)
3. Kimi 模拟版仍是串行调度,不支持 macro/sector/picker 并行
4. 流水线对 reviewer 阻断的反向传播暂未自动化(reviewer 全部淘汰时 Lead 直接输出空标的,不回滚 picker)
