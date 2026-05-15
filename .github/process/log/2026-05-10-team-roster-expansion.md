# Team 矩阵扩展:落盘 stock-daily-team 与 maintenance-team

- 日期:2026-05-10
- 触发:用户要求"将 Kimi 和 copilot 里的其他的 agent 体也转化为 team 模式,找出他们的 leader 和组员"

## 背景

`math-doc-team` 已在 `2026-05-10-agent-teams-setup.md` 落盘,但其余 agent 体系(Stock 业务线 + Maintenance 维护线)仍按 Subagent 模式调度,与 Agent Teams 协议不一致。

本次按"3 个 team(粗粒度,与现有 router 一一对应)"方案,把剩余 agent 全部组织进 Team 配置,并保留 Subagent 模式作为兼容回退。

## 动作

1. **新建** `.github/process/summary/teams/stock-daily-team.md`
   - Lead = `stock-daily-router`(每日行情分析总指挥)
   - Teammates(5 个):macro-analyst / sector-scout / stock-picker / stock-reviewer / backtest-feedback
   - 任务清单 D01-D09(对应 router 的 5 步流程 + 快照 + 日报 + 可选回测 + 归档)
   - 早停条件:宏观失败→fallback 0.3、板块全高危→中止 picker、reviewer 全淘汰→不强推

2. **新建** `.github/process/summary/teams/maintenance-team.md`
   - Lead = `maintenance-router`(维护体系总指挥)
   - Teammates(4 个):architect / software-engineer / code-reviewer / test-engineer
   - 任务清单 M01-M15(Phase 1 架构→Phase 2 测试→Phase 3 分任务实现→Phase 4 集成终审)
   - 早停条件:架构 3 轮被否、smoke check 3 次失败、终审被否回 Phase 1

3. **更新** `.github/process/summary/agent-teams-protocol.md`
   - "已注册团队列表"扩到 3 行(含 Lead 与 Teammates 列)
   - 追加 §4.1 "Lead 唯一性约束":每个 router 只能是一个 team 的 Lead;同一 agent 可作多 team 的 Teammate;Team 切换由触发词决定

4. **更新** `.github/process/current.md`
   - "已注册团队"从 1 行扩到 3 行
   - "当前可回读 log"追加本文件

## Team 矩阵摘要

| Team | Lead | 成员数 | 触发词 |
|---|---|---|---|
| stock-daily-team | stock-daily-router | 5 | "每日分析 / 行情分析 / 今天买什么" |
| math-doc-team | 主会话 | 2 | "完善审核稿 / 数学专家 / 多轮辩论" |
| maintenance-team | maintenance-router | 4 | "维护项目 / 重构 / 修复 bug / code review" |

## 设计要点

- **macro-analyst 跨 team 复用**:在 stock-daily-team 是 Teammate-1,在 math-doc-team 是 macro-critic,这是 Agent Teams 允许的(同一定义可多 team 实例化)
- **回测反馈定位为可选成员**:backtest-feedback 在 stock-daily-team 内默认 idle,只在用户明示或日报闭环时调用,避免与日常流水线节奏耦合
- **maintenance 完全隔离 stock 业务**:不读 `.github/AGENT_CONTEXT.md`,不调用 stock-* agent,共享 process 机制(错误手册等)但有独立 `process/maintenance/` 子树
- **保留 Subagent 模式作为回退**:Kimi 模拟版仍用 Router 循环调度,Claude Code 实验功能异常时自动降级

## 结果

- 3 个 team 配置文件全部落盘:`stock-daily-team.md`、`math-doc-team.md`、`maintenance-team.md`
- 协议总章已注册团队列表完整
- current.md 索引同步
- 用户重启 Claude Code 后,触发对应关键词即可启动相应 team(命令模板见各配置文件 §启动指令)

## 影响

- 旧 router agent 中的"调用子代理 X"语句,在 Team Lead 模式下应改为"派遣 teammate X 加入团队";原 prompt 不变,仅运行机制升级
- 错误手册 `agent-quality-playbook.md` 中 `agent_quality.fake_multi_agent_via_role_play` 的修复路径增加:对**所有 router agent**而非仅审稿任务
- 后续若新增专家 agent(如行业研究员、量化策略师),只需挂到对应 team 的 Teammate 列表,不需要重写 router 流程

## 待续

- Lead 唯一性约束的运行时检测:Claude Code 实验功能未来若提供 `team list` API,可自动校验
- backtest-feedback 是否拆为独立 backtest-loop-team(方案 B):待用户日常使用频率反馈后再决
- maintenance-team 的 Phase 3 并行实现:等 Claude Code 实验功能支持多 software-engineer 实例后启用
