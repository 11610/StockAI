# Agent Teams 启用与协议落地

- 日期:2026-05-10
- 触发:用户要求改用 Claude Code 实验功能 Agent Teams 模式,而非 Subagents 角色扮演

## 动作

1. **启用实验功能**:`.claude/settings.json` 顶部增加
   ```json
   "env": {
     "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"
   }
   ```
   需要重启 Claude Code 让 env 生效。

2. **协议总章**:新建 `.github/process/summary/agent-teams-protocol.md`,记录:
   - Subagents 与 Agent Teams 模式的根本区别(进程结构、上下文、通信、任务认领、适合场景)
   - Claude Code 启用方式(env + 重启 + 建队指令)
   - Kimi 模拟版方式(router 循环调度 + 共享工作区)
   - 团队配置最小字段(目标/成员/共享工作区/任务清单/终止条件/文件锁/失败处理)
   - 团队任务关键词识别(多 Agent / 团队 / 三轮审稿 等)
   - 已注册团队列表

3. **首个团队配置**:新建 `.github/process/summary/teams/math-doc-team.md`,定义:
   - Lead = 当前主会话
   - Teammate-1 = math-expert(数学建模专家)
   - Teammate-2 = macro-critic(宏观分析师)
   - 共享主稿:`.kimi/prompts/stock-math-model-expert.md` 与 `.github/agents/stock-math-model-expert.agent.md`
   - 讨论工作区:`.github/process/tmp/math-doc-team/`
   - 11 项任务(T01-T11)
   - 终止条件:最多 3 轮 + 整体审核 + 最终修订

4. **运行时清单**:新建 `.github/process/tmp/math-doc-team/tasks.md`(状态机:pending/in_progress/completed/blocked)

5. **同步双轨**:
   - `.claude/SETUP.md` 顶部增加"已启用实验功能"章节
   - `.kimi/AGENTS.md` 在"上下文防爆炸策略"后增加"Agent Teams 协议(Kimi 模拟版)"章节

6. **索引更新**:`.github/process/current.md` 在"当前优先 summary"中追加协议总章与团队配置链接

## 结果

- 设置层全部完成
- 用户重启 Claude Code 后即可启动 math-doc-team
- Kimi 模拟版直接可用,通过 router 循环调度 Agent 工具实现

## 影响

- 错误手册 `agent-quality-playbook.md` 中 `agent_quality.fake_multi_agent_via_role_play` 错误类型从此可用 Agent Teams 修复,而非仅靠 Subagents 工具
- 后续多轮审稿任务统一按团队协议运行,不再用一次性 Subagent 模式

## 待续

- 用户重启 Claude Code 让 env 生效
- 用户给 Lead 建队指令(见 `summary/teams/math-doc-team.md` 的"启动指令"节)
- math-doc-team 启动后,补全数学专家文档剩余审稿(T02-T11)
