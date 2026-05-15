# 维护体系当前状态

- 当前统一入口：先读 MAINTENANCE_AGENTS.md，再读当前 .agent 文件，然后读 .github/MAINTENANCE_CONTEXT.md。
- 当前过程文件机制：默认首读 .github/process/maintenance/current.md 与相关 summary 卡片；log 仅按索引回读。
- 当前工作流：四阶段为 架构设计 → 测试方案 → 分任务实现 → 集成终审。
- 当前真实聊天入口：.github/agents/maintenance-router.agent.md。
- 当前可选本地 CLI：run_maintenance.py，不是聊天主入口。

## 当前优先 summary

- 维护体系架构基线：summary/maintenance-baseline.md
- **新架构验证完成（2026-05-12）**：见下方

## 新架构验证结果（2026-05-12）

**目标**：验证 AI推理优先 + Playwright/SearchWeb核实 + 代码自动对比验证 的新架构

### Pipeline运行结果（总耗时 47分27秒）

| 阶段 | 状态 | 重试次数 | 说明 |
|------|------|----------|------|
| macro | ✅ 通过 | 0 | 一次通过，产物质量合格 |
| sector | ✅ 通过 | 0 | 一次通过，产物质量合格 |
| stock | ✅ 通过 | 2 | 第1次stocks为空，第2次profit_forecast缺失，第3次通过 |
| review | ✅ 通过 | 1 | 第1次decisions为空，第2次通过 |
| backtest | ✅ 通过 | 0 | 一次通过 |
| report | ✅ 通过 | - | 成功集成7条回测修正建议 |

### 已实施的修复

1. **双层校验机制**：Schema + 内容质量双重校验，成功检测stock和review的内容问题
2. **Feedback重试逻辑**：校验失败时终止进程并重启，附带previous_product避免丢失上下文
3. **Race condition修复**：重试前删除旧产物，避免立即再次读到错误产物
4. **过程文件追踪**：5个Agent prompt的research阶段强制读取 `data/summary/current.md` 和 `data/summary/repeated-error-playbook.md`
5. **阶段顺序调整**：backtest在report之前执行，report读取backtest产物注入feedback_context

## 当前可回读 log

- 暂无维护任务日志
