# maintenance-team 团队配置

- 创建日期:2026-05-10
- 适用任务:项目维护、重构、新增功能、bug 修复、代码审查的工程闭环流水线
- 与 `maintenance-router.agent.md` 中的 Phase 1-4 一一对应,Team Lead 模式下用 Agent Teams 协议替代原 `agent/runSubagent` 调度
- **完全隔离于业务体系**:不调用 stock-* agent,不污染 daily 流水线

## 目标

让架构师、软件工程师、代码审查、测试工程师在独立上下文中按 4 阶段闭环协作,完成"需求 → 架构 → 测试方案 → 分任务实现 → 集成终审"的工程交付,产出可运行代码 + 通过测试 + 更新后的架构文档。

## 成员

- **Lead**: `maintenance-router`(维护体系总指挥)
  - 职责:解析维护需求、按 Phase 1-4 派任务、跟踪 4 阶段 todo、汇总产出、最终更新 `.github/process/maintenance/current.md`
  - **不直接编码**;只做编排、阶段切换、终审汇总
  - 决策权:Phase 切换的判定(架构是否通过、测试讨论是否收敛、任务是否全部完成)
- **Teammate-1: architect**(对应 `maintenance-architect.agent.md`)
  - 职责:Phase 1 架构方案设计 + 任务分解;Phase 3 给软件工程师交付单任务上下文;Phase 4 更新架构文档
  - **不写实现代码**;只输出架构设计、接口定义、任务列表
  - 决策权:架构方案的最终署名;允许动态创建领域专家 sub-agent
- **Teammate-2: software-engineer**(对应 `maintenance-software-engineer.agent.md`)
  - 职责:Phase 2 测试方案三轮讨论(与 test-engineer 对线);Phase 3 按单任务实现代码;Phase 4 集成组装
  - **每次只接收并执行一个小任务**,不一次性实现整个方案
  - 决策权:实现细节(代码风格、变量命名、内部数据结构)
- **Teammate-3: code-reviewer**(对应 `maintenance-code-reviewer.agent.md`)
  - 职责:Phase 1 架构方案正反审核(完整性 / 风险 / 过度设计);Phase 4 最终代码正反审核
  - **正反审核机制**:必须同时给"通过点"与"风险点",不允许只表扬或只批评
  - 决策权:**对架构方案与最终代码有否决权**;否决时回滚到 architect 重新设计
- **Teammate-4: test-engineer**(对应 `maintenance-test-engineer.agent.md`)
  - 职责:Phase 2 测试方案撰写 + 三轮讨论(与 software-engineer 对线);Phase 3 每个任务的 smoke check 验证
  - 决策权:测试覆盖率与验收标准的最终署名

## 共享工作区

- **维护过程根目录**:`D:\StockAI\.github\process\maintenance\`
  - `current.md` — 当前维护状态(由 Lead 维护)
  - `summary/` — 维护体系常驻知识(架构标准、测试模式)
  - `log/` — 历次维护任务的归档日志
- **协作讨论工作区(临时)**:`D:\StockAI\.github\process\tmp\maintenance-team\`
  - `tasks.md` — 当前维护任务的 4 阶段 todo + 任务分解列表
  - `phase1-architecture.md` — Phase 1 架构方案
  - `phase1-review.md` — Phase 1 code-reviewer 正反审核结论
  - `phase2-test-plan.md` — Phase 2 测试方案最终版
  - `phase2-discussion.md` — Phase 2 三轮讨论纪要(测试 × 软工)
  - `phase3-task-{N}.md` — Phase 3 每个小任务的 architect 交付单 + 实现代码引用
  - `phase4-integration.md` — Phase 4 集成产物清单
  - `phase4-final-review.md` — Phase 4 code-reviewer 终审结论
  - `phase4-architecture-update.md` — Phase 4 架构文档更新 diff
- **代码变更落盘**:直接写入项目源码目录(`agent_runtime/` / `analysis/` 等)
- **写权限**:全成员
- **读权限**:全成员

## 任务清单(协议骨架,4 阶段闭环)

### Phase 1: 架构设计

| ID | 任务 | Handler | 依赖 | 状态 |
|---|---|---|---|---|
| M01 | Lead 解析维护需求,初始化 4 阶段 todo | Lead | — | pending |
| M02 | architect 输出架构方案 + 任务分解 → `phase1-architecture.md` | architect | M01 | pending |
| M03 | code-reviewer 正反审核 → `phase1-review.md` | code-reviewer | M02 | pending |
| M04 | Lead 判定:通过 → Phase 2;否决 → 回 M02 重新设计(最多 3 轮) | Lead | M03 | pending |

### Phase 2: 测试方案(按模块/阶段)

| ID | 任务 | Handler | 依赖 | 状态 |
|---|---|---|---|---|
| M05 | test-engineer 撰写初始测试方案 → `phase2-test-plan.md`(v1) | test-engineer | M04 | pending |
| M06 | 三轮讨论:轮 1 软工质疑、轮 2 软工提建议、轮 3 共识 → `phase2-discussion.md` | test-engineer + software-engineer | M05 | pending |
| M07 | software-engineer 生成集成测试代码,写入项目测试目录 | software-engineer | M06 | pending |

### Phase 3: 分任务实现

| ID | 任务 | Handler | 依赖 | 状态 |
|---|---|---|---|---|
| M08 | 对任务列表中每一项 N(来自 M02): architect 交付单 → `phase3-task-{N}.md` | architect | M07 | pending |
| M09 | software-engineer 实现该任务代码(只做这一个任务) | software-engineer | M08 | pending |
| M10 | test-engineer 运行 smoke check 验证 | test-engineer | M09 | pending |
| M11 | 通过 → 标记完成,Lead 进入下一任务;失败 → 回 M08 重新评估 | Lead | M10 | pending |

> M08-M11 对每个分解任务循环执行,直到任务列表全部完成

### Phase 4: 集成与终审

| ID | 任务 | Handler | 依赖 | 状态 |
|---|---|---|---|---|
| M12 | software-engineer 组装所有小任务代码为完整方案 → `phase4-integration.md` | software-engineer | M11(全部完成) | pending |
| M13 | code-reviewer 最终正反审核 → `phase4-final-review.md` | code-reviewer | M12 | pending |
| M14 | architect 更新架构文档 → `phase4-architecture-update.md` | architect | M13 | pending |
| M15 | Lead 更新 `.github/process/maintenance/current.md` 与 `summary/`,归档 tmp 到 log | Lead | M14 | pending |

## 流程图(简化)

```
[Lead M01] 需求解析 + 4 阶段 todo
   ↓
─── Phase 1 ──────────────────────────
[architect M02] 写 phase1-architecture.md
   ↓
[code-reviewer M03] 写 phase1-review.md(正反)
   ↓
[Lead M04] 通过? → Phase 2 / 否决? → 回 M02(最多 3 轮)
   ↓
─── Phase 2 ──────────────────────────
[test-engineer M05] 写 phase2-test-plan.md (v1)
   ↓
[test × 软工 M06] 三轮讨论 → phase2-discussion.md
   ↓
[software-engineer M07] 生成集成测试代码
   ↓
─── Phase 3(对每个分解任务循环)─────────
[architect M08] 写 phase3-task-{N}.md
   ↓
[software-engineer M09] 实现任务 N 代码
   ↓
[test-engineer M10] 跑 smoke check
   ↓
[Lead M11] 通过 → 下一任务 / 失败 → 回 M08(最多 3 轮)
   ↓ (所有任务完成后)
─── Phase 4 ──────────────────────────
[software-engineer M12] 组装 → phase4-integration.md
   ↓
[code-reviewer M13] 终审 → phase4-final-review.md
   ↓
[architect M14] 更新架构文档 → phase4-architecture-update.md
   ↓
[Lead M15] 更新 maintenance/current.md + summary,归档 tmp 到 log
```

## 终止条件

- **正常收敛**:M15 完成,所有产物落盘到 `agent_runtime/` 或 `analysis/`,架构文档已更新
- **早停**:
  - M04 同一架构方案 3 轮被否 → Lead 强制收尾,把"未解决项"写入 `phase1-deadlock.md`,提示用户介入
  - M11 同一分解任务 3 次失败 → 标记该任务"延期",转入"未实现项"清单,继续后续任务
  - M13 终审被否 → 回到 M02 重新设计架构(整轮重启)
- **超时**:任一成员 60 分钟无输出视为卡住,Lead 介入或终止重派

## 文件锁

- 同一时间只允许一个成员写各自的 `phase{N}-*.md`
- 修改前在 `tmp/maintenance-team/.lock-<member-name>` 写入时间戳,完成后立即删除
- **代码文件**:Phase 3 各任务并行风险高,Lead 串行派遣 software-engineer,避免多任务同时写同一源文件
- 三轮讨论(M06)按"轮号-发言人"的子标题分段写入 `phase2-discussion.md`,**不允许覆盖前几轮内容**

## 失败处理

1. **architect 不输出任务分解,只给整体方案** → Lead 退回 M02,要求"必须分解到可独立执行的小任务"
2. **code-reviewer 只夸不批 / 只批不夸** → Lead 退回 M03,要求按"正面 + 反面"双段输出
3. **三轮讨论(M06)不收敛** → Lead 强制定稿,把"分歧项"列入 `phase2-test-plan.md` 的"未达成共识"附录
4. **smoke check 反复失败** → 触发 M11 早停,记录到"未实现项",维护任务降级为"部分完成"
5. **代码变更引入运行期错误** → Lead 触发 `summary/repeated-error-playbook.md` 的固定流程,优先回滚

## 启动指令(供 Lead 在新会话中复用)

### Claude Code(实验功能开启后)

```
Create an agent team named "maintenance-team" with 4 teammates:
- architect: 架构师。读 .github/agents/maintenance-architect.agent.md 与
  .kimi/prompts/maintenance-architect.md 作为角色定义。
- software-engineer: 软件工程师。读 .github/agents/maintenance-software-engineer.agent.md
  与 .kimi/prompts/maintenance-software-engineer.md 作为角色定义。
- code-reviewer: 代码审查。读 .github/agents/maintenance-code-reviewer.agent.md 与
  .kimi/prompts/maintenance-code-reviewer.md 作为角色定义。
- test-engineer: 测试工程师。读 .github/agents/maintenance-test-engineer.agent.md 与
  .kimi/prompts/maintenance-test-engineer.md 作为角色定义。

任务清单见 .github/process/summary/teams/maintenance-team.md 第"任务清单"节(M01-M15)。
共享工作区见同文件第"共享工作区"节。
按 .github/process/summary/agent-teams-protocol.md 第 §3 协议运行。

Lead 角色按 maintenance-router.agent.md 工作流程执行;严禁调用 stock-* agent。
```

### Kimi 模拟版

```
触发 maintenance-router,告诉它:
"按 .github/process/summary/teams/maintenance-team.md 协议,模拟 Agent Teams 流程。
你作为 Lead,用 Agent 工具循环调度 4 个 teammate 完成 M01-M15。
Phase 切换前必须读取 phase{N}-*.md 确认产物完整,再派下一阶段。"
```

## 与其他 team 的关系

- **完全隔离 stock-daily-team / math-doc-team**:不读 `.github/AGENT_CONTEXT.md` 业务文档,不调用 stock-* agent
- **共享 process 机制**:错误手册 / 重复错误固化机制与 stock 业务线共用 `summary/repeated-error-playbook.md`,但维护任务的过程文件在 `process/maintenance/` 子树
- **可被 Lead 升级触发**:当主会话识别到"维护项目/重构/添加功能/修复 bug"等关键词时,从 stock-daily-router 路径切到 maintenance-router 路径

## 局限

1. Phase 3 当前是**串行实现**(每次只派 software-engineer 做一个任务),不支持并行;Claude Code 实验功能未来若支持并行 teammate,可改为多 software-engineer 实例
2. Lead 是 maintenance-router,**不可同时**作为 stock-daily-team 的 Lead(单 Lead 约束)
3. architect 动态创建领域专家 sub-agent 的能力,在 Agent Teams 模式下需通过"派新 teammate 加入本 team"实现,而非传统 Subagent 调用
4. Kimi 模拟版仍是串行调度,三轮讨论(M06)需 Router 手动循环
