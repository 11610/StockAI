# Agent Teams 协议(Claude Code + Kimi 双轨)

- 创建日期:2026-05-09
- 适用范围:本项目内所有需要"多 Agent 持久协作 + 多轮往返"的任务
- 与 Subagents 模式的根本区别见 §1

## 1. 与 Subagents 模式的区别

| 维度 | Subagents 模式 | Agent Teams 模式 |
|---|---|---|
| 进程结构 | 主会话内派遣临时子进程 | 多个**独立** Claude Code 实例 |
| 上下文 | 子进程完成后销毁,无身份 | Teammate 有持久身份,跨任务复用 |
| 通信 | 主进程通过 prompt 注入参数 | Teammates 通过共享 task list + mailbox 互发消息 |
| 任务认领 | 主进程显式分配 | Teammate 自动认领 pending 任务,文件锁防抢 |
| 适合场景 | 单次研究、并行查询 | 多轮审稿、跨角色辩论、长任务分工 |

**判定原则**:任务需要"同一组角色反复往返、互相质疑、收敛后落盘"时,用 Agent Teams;只是一次性查询/独立子任务,用 Subagents。

## 2. 启用方式

### Claude Code(实验功能)

1. `.claude/settings.json` 中加入:
   ```json
   "env": {
     "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"
   }
   ```
2. 重启 Claude Code 让 env 生效
3. 告诉 Lead:`Create an agent team for <topic>. Tasks: ... Members: ...`,Claude 自动建队
4. 默认 in-process 模式:`Shift+Down` 切换到 teammate
5. 可选 tmux 模式:`"teammateMode": "tmux"`(Windows 用户跳过,默认 in-process)

任务列表存放路径:`~/.claude/tasks/{team-name}/`

### Kimi Code CLI(模拟版)

Kimi 没有原生 Agent Teams 实验功能,但可用以下方式**模拟**等效协议:

1. Router agent(`stock-daily-router` / `maintenance-router`)的 prompt 中识别"团队任务关键词"(见 §3.4)
2. Router 启动时不直接派遣单个 Subagent,而是按 §3 的协议**循环调度**:
   - 第 N 轮:用 `Agent` 工具派遣 teammate-A 完成任务,把输出写入共享工作区
   - 第 N+1 轮:派遣 teammate-B 读共享工作区,提出反馈,写回
   - 直到达到终止条件
3. 共享工作区固定为 `backtest/<topic>_review_pending/` 或 `.github/process/tmp/<team-name>/`
4. 任务清单用 `.github/process/tmp/<team-name>/tasks.md` 维持

## 3. 团队配置规范

### 3.1 配置文件位置

| 平台 | 路径 | 格式 |
|---|---|---|
| Claude Code | `.github/process/summary/teams/<team-name>.md` | Markdown(自然语言) |
| Kimi | 同上 + 在对应 router prompt 里引用 | 同上 |

**双轨共用**:团队协议文件统一放 `.github/process/summary/teams/<team-name>.md`,Claude Code 和 Kimi 都从这里读。

### 3.2 团队配置最小字段

```markdown
# <team-name> 团队配置

## 目标
<一句话说明这个团队解决什么问题>

## 成员
- **Lead**: <agent-name>(主会话角色)
- **Teammate-1**: <agent-name>(职责)
- **Teammate-2**: <agent-name>(职责)
- ...

## 共享工作区
- 路径: <绝对路径>
- 写权限: 全成员
- 读权限: 全成员

## 任务清单(协议骨架)
1. <任务 1>(handler: <成员名>)
2. <任务 2>(handler: <成员名>)
3. ...

## 终止条件
- 最大轮数: N
- 收敛信号: <可观察的结束标志>
- 超时: <时长>

## 文件锁
- 同一时间只允许一个成员修改共享工作区文件
- 锁文件: `<共享工作区>/.lock-<member-name>`

## 失败处理
- Teammate 卡住超过 X 分钟 → Lead 介入或终止
- 三轮未收敛 → Lead 强制收尾,记录未收敛项
```

### 3.3 Lead 与 Teammate 的能力边界

- **Lead**: 仅做编排、汇总、最终落盘,不替代 teammate 输出内容
- **Teammate**: 在自己的角色边界内行动,不越位
- **Mailbox 消息要求**: 短、明确、可执行;不允许在 mailbox 里大段贴原始数据

### 3.4 团队任务关键词(Router 自动识别)

Router 看到以下关键词应该按 Agent Teams 协议运行,而不是直接调度单个 Subagent:

- "多 Agent 协作 / 团队 / 多轮辩论 / 三轮审稿 / 跨角色审核"
- "X agent 提出, Y agent 质疑"
- "agent team / agent teams"
- "数学专家 + 宏观分析师 协同"

## 4. 已注册团队列表

| 团队名 | Lead | Teammates | 配置文件 | 状态 | 用途 |
|---|---|---|---|---|---|
| stock-daily-team | stock-daily-router | macro-analyst / sector-scout / stock-picker / stock-reviewer / backtest-feedback | `.github/process/summary/teams/stock-daily-team.md` | active | 每日 A 股行情分析全流水线(宏观→板块→个股→审核→快照) |
| math-doc-team | 主会话(team-lead) | math-expert / macro-critic | `.github/process/summary/teams/math-doc-team.md` | active | 数学专家文档补全/审核 + 宏观分析师多轮质疑 |
| maintenance-team | maintenance-router | architect / software-engineer / code-reviewer / test-engineer | `.github/process/summary/teams/maintenance-team.md` | active | 项目维护/重构/bug 修复闭环工程流水线(Phase 1-4) |

新增团队时,在此表追加一行,并在 `.github/process/summary/teams/` 下放配置文件。

### 4.1 Lead 唯一性约束

- 每个 router agent(stock-daily-router / maintenance-router)只能作为**一个**Team 的 Lead
- 同一 agent 定义可作为多个 Team 的 **Teammate**(如 macro-analyst 既在 stock-daily-team 也在 math-doc-team 中)
- 主会话(team-lead 角色)在不绑定具体 router 时,可作为跨议题 Team 的 Lead(如 math-doc-team)
- Team 切换由用户触发词决定:
  - "每日分析 / 行情分析 / 今天买什么" → stock-daily-team
  - "完善审核稿 / 数学专家 / 多轮辩论 / 三轮审稿" → math-doc-team
  - "维护项目 / 重构 / 添加功能 / 修复 bug / code review" → maintenance-team

## 5. 局限与注意事项

1. **Claude Code 实验功能可能变更**:`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` 是实验性的,未来 API 可能变化
2. **Windows + in-process**:Windows 终端默认用 in-process,`Shift+Down` 切换 teammate;若用 tmux 需先装 WSL + tmux
3. **Kimi 模拟版的局限**:Kimi 模拟版没有真正的并行,所有 teammate 还是串行调度;不支持"teammates 直接互发消息"
4. **共享工作区一致性**:Claude Code 和 Kimi 共用 `.github/process/summary/teams/` 与 `backtest/<topic>_review_pending/`,不允许各自维护一份
5. **错误手册**:未按团队协议运行时(如直接派单个 Subagent 假冒团队),记录到 `.github/process/summary/agent-quality-playbook.md` 的 `agent_quality.fake_multi_agent_via_role_play` 错误键
