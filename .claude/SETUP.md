# Claude Code 项目配置说明

本文档记录本项目针对 Claude Code 的优化配置。修改日期: 2026-05-10。

## 已启用实验功能

| 功能 | 启用方式 | 用途 |
|------|---------|------|
| **Agent Teams** | `.claude/settings.json` 中 `"env": {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"}` | 多个独立 Claude Code 实例 + 共享 task list + mailbox,用于多轮审稿、跨角色辩论。协议见 `.github/process/summary/agent-teams-protocol.md` |

启用后必须**重启 Claude Code** 让 env 生效。已注册团队列表见 `.github/process/summary/teams/`。

## 已安装 MCP 服务器

| 名称 | 用途 | 状态 |
|------|------|------|
| **context7** | 实时获取 akshare/pandas/numpy 等库的最新文档，减少 API 幻觉 | 全局可用 |
| **sequential-thinking** | 复杂回测/选股推理时增强分步思考 | 全局可用 |
| **puppeteer** | 验证 gov.cn 政策事件源、调试 akshare 抓取问题 | 全局可用 |

查看状态: `claude mcp list`

## 项目级配置 (`.claude/settings.json`)

### 权限白名单
- **自动通过**: 项目入口脚本 (`run_daily_commander.py` 等)、`python -m agent_runtime.*`、只读 git 操作、`ls/pwd/wc/head/tail`
- **询问确认**: 包安装/卸载、文件删除/移动、`git push`、网络请求、容器操作
- **直接拒绝**: `rm -rf /`、强制 push main/master、`.github/APIToken.md` 访问、系统目录写入

### Hooks 自动化
1. **PreToolUse (Bash)** — 每条 Bash 命令执行前，由轻量模型进行安全审核，自动放行常规操作，拦截灾难性命令。
2. **PostToolUse (Write/Edit)** — 保存 `.py` 文件后自动运行 `python -m py_compile` 语法检查。

### Statusline 状态栏
底部状态栏显示:
- `[StockAI] Snap:{最新快照日期} | Tmp:{process/tmp 待办数}`
- 每 30 秒刷新

### 其他设置
- `viewMode: verbose` — 详细输出模式
- `language: chinese` — 中文回复
- `autoCompactEnabled: true` — 自动压缩长对话

## 自定义命令 (`.claude/commands/`)

尝试创建了以下快捷命令(兼容性取决于 Claude Code 版本):
- `/daily` — 运行日度分析流水线
- `/feedback` — 运行回测反馈
- `/snapshot` — 快速快照测试

如果无法通过斜杠调用，可直接阅读对应 `.md` 文件获取命令。

## CLAUDE.md 增强

在原有基础上新增了 **Task Templates** 章节:
1. **分析报告生成模板** — 宏观→政策→行业→选股→风险→计划的六段式结构
2. **选股决策审查清单** — 8 项强制检查点(数据时效性、hard constraints、信号一致性、风险控制等)
3. **快照对比规则** — 日期对齐、宏观diff、行业迁移、选股池变动、反馈闭环五维度
