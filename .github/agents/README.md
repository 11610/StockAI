# Copilot Agent 配置说明

此目录下的 `.agent.md` 文件是 **VS Code Chat (Copilot) 的 Agent 配置**。

## 双轨并行说明

本项目同时支持 **Copilot (VS Code Chat)** 和 **Kimi Code CLI** 两个入口：

| 平台 | Agent 定义位置 | 当前状态 |
|------|---------------|---------|
| **Copilot (VS Code Chat)** | `.github/agents/*.agent.md` | ✅ **活跃使用** |
| **Kimi Code CLI** | `.kimi/agents/*.yaml` + `.kimi/prompts/*.md` | ✅ **活跃使用** |

## 对应关系

| Copilot 配置 | Kimi CLI 配置 | 角色 |
|-------------|--------------|------|
| `stock-daily-router.agent.md` | `.kimi/agents/stock-daily-router.yaml` | 每日行情分析总指挥 |
| `stock-macro-analyst.agent.md` | `.kimi/agents/stock-macro-analyst.yaml` | 宏观分析师 |
| `stock-sector-scout.agent.md` | `.kimi/agents/stock-sector-scout.yaml` | 板块侦察员 |
| `stock-picker.agent.md` | `.kimi/agents/stock-picker.yaml` | 个股筛选 |
| `stock-reviewer.agent.md` | `.kimi/agents/stock-reviewer.yaml` | 风险审核 |
| `backtest-feedback.agent.md` | `.kimi/agents/backtest-feedback.yaml` | 回测修正 |
| `maintenance-router.agent.md` | `.kimi/agents/maintenance-router.yaml` | 维护总指挥 |

## 修改同步规则

- 修改 Copilot 侧配置后，**必须检查** Kimi 侧是否需要同步更新
- 修改 Kimi 侧配置后，**必须检查** Copilot 侧是否需要同步更新
- 过程文件目录已统一迁移到 `data/`（Kimi 默认写入），Copilot 配置中的过程文件路径也应逐步迁移到 `data/`

## 过程文件目录变更

| 旧路径（Copilot 历史） | 新路径（双轨统一） | 说明 |
|----------------------|-------------------|------|
| `.github/process/tmp/` | `data/tmp/` | 临时产物 |
| `.github/process/log/` | `data/logs/` | 日志 |
| `.github/process/summary/` | `data/summary/` | 摘要卡片 |
| `.github/process/current.md` | `data/summary/current.md` | 当前状态索引 |

Copilot Agent 在读取过程文件时，**优先使用新路径 `data/`**。旧路径 `.github/process/` 保留只读参考。
