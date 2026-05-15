# .kimi/AGENTS.md — Kimi Code CLI 专用配置说明

> 本文档面向在 Kimi Code CLI 中运行的 AI Agent，说明 Kimi 专属入口、Agent 加载方式与上下文管理策略。

## Kimi 入口与加载方式

### 主入口

```bash
# 每日行情分析总指挥
kimi --agent-file .kimi/agents/stock-daily-router.yaml

# 维护体系总指挥
kimi --agent-file .kimi/agents/maintenance-router.yaml
```

### 单独调用子Agent（调试/研究）

```bash
kimi --agent-file .kimi/agents/stock-macro-analyst.yaml
kimi --agent-file .kimi/agents/stock-sector-scout.yaml
kimi --agent-file .kimi/agents/stock-picker.yaml
kimi --agent-file .kimi/agents/stock-reviewer.yaml
kimi --agent-file .kimi/agents/backtest-feedback.yaml
kimi --agent-file .kimi/agents/stock-math-model-expert.yaml
```

### 项目级配置

```bash
kimi --config-file .kimi/config.toml
```

## Agent 架构差异（Copilot → Kimi）

| 维度 | Copilot (旧) | Kimi Code CLI (新) |
|------|-------------|-------------------|
| Agent定义 | `.github/agents/*.agent.md` (YAML frontmatter + Markdown) | `.kimi/agents/*.yaml` (YAML) + `.kimi/prompts/*.md` (system prompt) |
| 子Agent调用 | `agent/runSubagent` 工具 | `Shell` 工具启动 `kimi --agent-file` 独立CLI进程（已废弃 `Agent` 工具派遣方式） |
| Skill位置 | `.github/skills/` 或 `.claude/skills/` | `.kimi/skills/`（项目级）、`~/.kimi/skills/`（用户级） |
| 上下文缓存 | `vscode/memory` + 手动过程文件 | Kimi自动compaction + 过程文件机制 |
| 脚本执行 | `execute/runInTerminal` | `Shell` 工具 |
| Hooks | `PreToolUse` / `PostToolUse` | 不支持（已在 `config.toml` 中用 `loop_control` 替代上下文管理） |
| 配置 | `.claude/settings.json` | `.kimi/config.toml` |

## 上下文防爆炸策略（Kimi专用）

Kimi Code CLI 已内置自动上下文压缩（compaction），本项目通过 `.kimi/config.toml` 做了专门调优：

```toml
[loop_control]
reserved_context_size = 60000      # 预留60K token给响应
compaction_trigger_ratio = 0.80    # 上下文使用率达80%时自动压缩
max_steps_per_turn = 1000          # 单轮最大步数上限
```

**额外策略**：
1. **过程文件机制**仍然有效（`data/summary/current.md`、`summary/`、`log/`、`tmp/`），用于在会话间持久化状态。
2. **独立CLI进程隔离**：总指挥通过 `Shell` 工具执行 `kimi --agent-file` 启动独立Kimi CLI进程。每个进程是完全独立的操作系统进程，拥有独立完整上下文，不受父进程生命周期限制，不污染总指挥上下文。
3. **Skill分层加载**：项目级Skill（`.kimi/skills/`）只在该项目生效，避免全局Skill污染上下文。
4. **最小阅读路径**：新会话按 AGENTS.md → .agent.md → AGENT_CONTEXT.md → current.md 顺序读取，不展开全量代码。

## Agent Teams 协议（Kimi 模拟版）

Kimi 没有 Claude Code 的 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` 实验功能，但本项目通过以下方式**模拟**等效协议：

1. **协议总章**：`data/summary/agent-teams-protocol.md`（Claude Code 与 Kimi 共用）
2. **已注册团队**：`data/summary/teams/<team-name>.md`
3. **Kimi 模拟方式**：
   - Router agent 识别"团队任务关键词"（如"多 Agent 协作 / 三轮审稿 / agent team"）
   - 不直接派遣单个 Subagent，而是按团队配置文件的"任务清单"**循环调度** `Shell` 工具启动独立 `kimi --agent-file` 进程
   - 第 N 轮派遣 teammate-A，把输出写入共享工作区
   - 第 N+1 轮派遣 teammate-B 读共享工作区、提反馈、写回
   - 直到达到终止条件（最大轮数 / 收敛信号 / 超时）
4. **共享工作区**：固定为 `backtest/<topic>_review_pending/` 或 `data/tmp/<team-name>/`
5. **限制**：
   - Kimi 模拟版串行调度，不支持真正的并行
   - 不支持 teammates 直接互发消息（必须通过共享文件区交互）
   - 文件锁依赖成员自觉

详细协议（含 Claude Code 与 Kimi 双轨启动方式）见 `data/summary/agent-teams-protocol.md`。

## Skill 列表（项目级）

| Skill | 路径 | 用途 |
|-------|------|------|
| workflow-discipline | `.kimi/skills/workflow-discipline/SKILL.md` | **强制工作流纪律：先调研→再规划→后执行** |
| agent-orchestration | `.kimi/skills/agent-orchestration/SKILL.md` | 7个Agent的调度规范、上下文传递标准 |
| stock-analysis | `.kimi/skills/stock-analysis/SKILL.md` | A股领域知识库、akshare接口速查、筛选标准 |
| project-rules | `.kimi/skills/project-rules/SKILL.md` | 项目开发规范、禁止引用项、代码风格 |
| akshare-debug | `.kimi/skills/akshare-debug/SKILL.md` | akshare报错排查、列名兼容、网络降级 |
| backtest-workflow | `.kimi/skills/backtest-workflow/SKILL.md` | 回测修正流程、状态机、失败归因 |

## 注意事项

- `.kimi/agents/*.yaml` 中的 `subagents` 定义仅作为文档索引，**不再通过 `Agent` 工具派遣**。实际调度通过 `Shell` 工具执行 `kimi --agent-file` 启动独立CLI进程，或通过 `python run_daily_commander.py` 由编排器自动串行启动。
- 若从 Copilot 迁移来的旧会话引用了 `.github/agents/*.agent.md`，这些文件保留作参考，但 **Kimi 不再直接读取** `.github/agents/` 下的 `.agent.md` 作为 Agent 定义。
- 保持 `.github/skills/` 与 `.kimi/skills/` 同步更新；若修改了 Skill 内容，建议同时更新两个目录。
