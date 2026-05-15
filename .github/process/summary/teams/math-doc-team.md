# math-doc-team 团队配置

- 创建日期:2026-05-09
- 适用任务:数学建模专家文档补全 + 多轮独立审稿

## 目标

让数学建模专家(`stock-math-model-expert`)与宏观分析师(`stock-macro-analyst`)在独立上下文中,通过共享 task list 完成数学审稿文档的补全、三轮往返质疑、整体审核与最终修订。

## 成员

- **Lead**: 当前主会话(承担 `stock-daily-router` 的编排职责)
  - 职责:建队、派任务、汇总成果、最终双轨同步落盘
  - **不替代** teammate 输出文档正文或审稿意见
- **Teammate-1: math-expert**(对应 `stock-math-model-expert.agent.md`)
  - 职责:写文档草稿、回应宏观质疑、最终修订
  - 决策权:对模型数学合理性、参数取值、统计检验有最终否决权
- **Teammate-2: macro-critic**(对应 `stock-macro-analyst.agent.md`)
  - 职责:从经济解释、政策传导、A 股市场实际场景角度提出三轮质疑、整体审核
  - 决策权:对经济解释合理性、 $\Delta E$ 增量是否为正有评估权

## 共享工作区

- **主稿文件**:
  - Kimi 版: `D:\StockAI\.kimi\prompts\stock-math-model-expert.md`
  - Copilot 版: `D:\StockAI\.github\agents\stock-math-model-expert.agent.md`
- **讨论与质疑工作区**: `D:\StockAI\.github\process\tmp\math-doc-team\`
  - `tasks.md` — 任务清单与状态
  - `round-1-challenge.md` — 第一轮宏观质疑
  - `round-1-response.md` — 第一轮数学专家回应
  - `round-2-challenge.md` — 第二轮宏观质疑
  - `round-2-response.md` — 第二轮数学专家回应
  - `round-3-challenge.md` — 第三轮宏观质疑
  - `round-3-response.md` — 第三轮数学专家回应
  - `full-review.md` — 宏观分析师整体审核
  - `final-revision.md` — 数学专家最终修订
- **写权限**: 全成员
- **读权限**: 全成员

## 任务清单(协议骨架)

| ID | 任务 | Handler | 状态 |
|---|---|---|---|
| T01 | 完成数学专家文档主稿(§1-§13) | math-expert | partial(§1-§7 已完成,§8-§13 待续) |
| T02 | 第 1 轮:宏观分析师对 §1-§5 提质疑 | macro-critic | pending |
| T03 | 第 1 轮:数学专家逐条回应 §1-§5 质疑 | math-expert | pending |
| T04 | 第 2 轮:宏观分析师对 §6-§9 提质疑 | macro-critic | pending |
| T05 | 第 2 轮:数学专家逐条回应 §6-§9 质疑 | math-expert | pending |
| T06 | 第 3 轮:宏观分析师对 §10-§13 提质疑 | macro-critic | pending |
| T07 | 第 3 轮:数学专家逐条回应 §10-§13 质疑 | math-expert | pending |
| T08 | 宏观分析师整体审核(全文一致性、流程清晰度、可落地性) | macro-critic | pending |
| T09 | 数学专家最终修订(整合三轮质疑+整体审核) | math-expert | pending |
| T10 | Lead 同步落盘 Copilot + Kimi 双轨,验证一致性 | Lead | pending |
| T11 | Lead 清理 tmp 工作区,升级到 summary 或删除 | Lead | pending |

## 终止条件

- **最大轮数**: 3 轮(数学专家与宏观分析师之间)+ 1 次整体审核 + 1 次最终修订
- **收敛信号**: 第 3 轮质疑后,数学专家与宏观分析师在每条立场上达成一致,或明确记录"未收敛项"
- **超时**: 单个任务 60 分钟无更新视为卡住,Lead 介入

## 文件锁

- 同一时间只允许一个成员修改 `D:\StockAI\.kimi\prompts\stock-math-model-expert.md` 主稿
- 修改前在 `tmp/math-doc-team/.lock-<member-name>` 写入时间戳
- 修改后立即删除锁文件
- 质疑/回应文件按"一文件一成员"分离,避免冲突

## 失败处理

1. **Teammate 卡住超过 60 分钟** → Lead 切到该 teammate 直接介入(`Shift+Down` 切换),或终止该 teammate 重派
2. **三轮仍未收敛** → Lead 在 `final-revision.md` 中明确列出"未收敛项",数学专家保留最终否决权
3. **共享工作区文件冲突** → 优先信文件锁,后写者必须 merge
4. **Claude Code 实验功能异常** → 降级到 Kimi 模拟版,Lead 用 `Agent` 工具循环调度

## 启动指令(供 Lead 在新会话中复用)

### Claude Code(实验功能开启后)

```
Create an agent team named "math-doc-team" with 2 teammates:
- math-expert: 数学建模专家,负责写数学审稿文档和回应质疑。读 .kimi/prompts/stock-math-model-expert.md 作为角色定义。
- macro-critic: 宏观分析师,负责三轮独立质疑+整体审核。读 .kimi/prompts/stock-macro-analyst.md 作为角色定义。

任务清单见 D:\StockAI\.github\process\summary\teams\math-doc-team.md 第"任务清单"节。
共享工作区见同文件第"共享工作区"节。
按 D:\StockAI\.github\process\summary\agent-teams-protocol.md 第 §3 协议运行。
```

### Kimi 模拟版

```
触发 stock-daily-router,告诉它:
"按 .github/process/summary/teams/math-doc-team.md 协议,模拟 Agent Teams 流程。
你作为 Lead,用 Agent 工具循环调度 math-expert 和 macro-critic 完成 T01-T11。
每轮派完后读取共享工作区,把状态更新到 tasks.md。"
```

## 当前状态

- [x] 团队配置文件创建(本文件)
- [x] T01 部分完成:Kimi 主稿 §1-§7 已写入
- [ ] T01 剩余:§8-§13 待续(被用户切换到 Agent Teams 流程而暂停)
- [ ] T02-T11 全部 pending,等用户启动团队后开始

## 局限

1. 本配置假设 Lead 是当前主会话;若用户切换到全新 Claude Code 会话,Lead 身份需重新确认
2. Kimi 模拟版串行调度,效率不如 Claude Code 真实并行
3. 文件锁机制依赖成员自觉,Claude Code 实验功能尚未提供原生锁
