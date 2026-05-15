# Kimi Code CLI 新会话必读清单

> 每次启动 Kimi Code CLI 的新会话前，先读本文档。它能防止你再犯 `agent-quality-playbook.md` 中已记录的质量错误。

---

## 会话启动正确方式

```bash
kimi --agent-file .kimi/agents/stock-daily-router.yaml --config-file .kimi/config.toml
```

**没有 `--agent-file`，你就不是 router agent**——你会失去 `Agent` 工具和所有子Agent定义，变成普通通用agent。

---

## 会话启动后，按此顺序读取

1. **`.kimi/skills/project-context/SKILL.md`** — ⭐ **必读**：项目全局上下文（架构框架 + 已知缺陷 + 数据流规则）
2. **`.kimi/skills/workflow-discipline/SKILL.md`** — ⭐ **必读**：工作流纪律（先调研→再规划→后执行）
3. **`.github/AGENT_CONTEXT.md`** — 统一入口：阅读顺序、架构边界、单主线流程
4. **`data/summary/current.md`** — 当前过程状态，了解仓库当前进度和阻塞
4. **`data/summary/`** — 关键摘要卡片：
   - `repeated-error-playbook.md` — 已固化错误（≥3次），调度前必须检查
   - `agent-quality-playbook.md` — 已记录的agent行为错误，防止再犯
5. **本router的agent定义**：
   - `.kimi/agents/stock-daily-router.yaml` — 本agent的工具和子Agent列表
   - `.kimi/prompts/stock-daily-router.md` — 本agent的系统prompt（即本文档的完整版）

**读完以上再开始工作。禁止跳过第1项。**

---

## 已记录的质量错误（不要再犯）

| 错误键 | 含义 | 避免方法 |
|--------|------|----------|
| `skip_project_knowledge_before_writing` | 未读项目知识就写文档 | 先读AGENT_CONTEXT.md和summary/ |
| `fake_multi_agent_via_role_play` | 单Agent角色扮演，未用`Agent`工具 | 必须用`Agent`工具派遣子Agent |
| `context_explosion_strategy_unused` | 未使用过程文件四层机制 | 使用`data/`已有机制 |
| `write_without_dual_config_sync` | 修改Kimi版未同步Copilot版 | 修改后对比`.github/agents/`对应文件 |
| `formula_format_inconsistent_with_project` | 公式格式与项目规范不一致 | 参考`.kimi/skills/stock-analysis/SKILL.md` |

---

## 多Agent调度规则（Kimi版）

- **六终端架构**：1个总指挥（当前会话）+ 5个独立Kimi CLI进程（macro → sector → stock picker → reviewer → backtest feedback）。
- **必须使用 `Shell` 工具启动核心 worker 的独立进程**：5 个分析 worker（macro/sector/picker/reviewer/backtest）通过 `python run_daily_commander.py` 由编排器自动串行启动，或逐个手动执行 `kimi --agent-file .kimi/agents/XXX.yaml`。
- **允许 `Agent` 工具做探索性调研**：总指挥当前会话可用 `Agent` 工具启动**探索型子Agent**（如 `explore`/`general-purpose`）做代码审查、文档搜索、产物预读等辅助调研。探索子Agent不替代核心分析 worker。
- **禁止角色扮演**：不要在主进程里切换身份做子Agent的分析工作——核心分析必须启动真正的独立CLI进程。

---

## 项目已有机制（不要重复发明）

| 机制 | 位置 | 用途 |
|------|------|------|
| 错误日志 | `agent_runtime/analysis_logging.py` | `record_error_event()` 自动累计，3次更新playbook |
| 重复错误手册 | `data/summary/repeated-error-playbook.md` | 固化错误+固定流程 |
| 过程文件四层 | `data/summary/RULES.md` | tmp→summary→log→current |
| Agent质量手册 | `data/summary/agent-quality-playbook.md` | 记录agent行为错误 |
| 推理日志 | `data/logs/stock_decision_traces/` | 每日推理轨迹 |
| 交易日历 | `analysis/trading_calendar.py` | 全项目唯一交易日权威 |

---

## 禁止引用（已删除目录）

- `trading/`
- `agents/backtest_feedback_agent.py`
- `run_backtest.py`
- `STRATEGY_MAINLINES.md`

> ⚠️ `data/` **不是已删除目录**——它是当前活跃的过程文件根目录（取代 `.github/process/`）。所有产物、日志、summary 都写入 `data/`。
