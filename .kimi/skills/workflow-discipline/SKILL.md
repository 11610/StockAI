# 工作流纪律：先调研 → 再规划 → 后执行

> 本规范适用于**所有**参与 StockAI 项目的 AI 会话——无论是当前总指挥会话，还是由总指挥启动的 Kimi CLI 独立进程。**不可跳过、不可敷衍。**

---

## 核心纪律（三条铁律）

### 纪律一：先调研，后动手

**任何任务开始前，必须先调研。**

调研方式（按优先级）：
1. **使用 `Agent` 工具启动子Agent**做针对性探索（如 `explore` 子Agent审查代码）
2. **使用 `SearchWeb` 或 `FetchURL`** 联网查询外部信息
3. **使用 `ReadFile`、`Glob`、`Grep`** 查询项目内部文件

**禁止行为**：
- ❌ 用户一提需求就立刻动手改代码
- ❌ 不看项目上下文就写新文件
- ❌ 不查重复错误手册就重复已知的失败路径

### 纪律二：先规划，后执行

**调研完成后，必须先设置 Todo List，再动手执行。**

使用 `SetTodoList` 工具：
- 将任务拆分为可追踪的子任务
- 每完成一个子任务，更新状态（in_progress → done）
- 复杂任务必须拆分，简单任务至少设置一个待办项

**禁止行为**：
- ❌ 不设置 Todo List 就直接改文件
- ❌ Todo List 设置后不再更新（变成僵尸列表）

### 纪律三：总指挥亲自调度，独立进程自律执行

#### 总指挥会话（当前会话）

你是总指挥，**必须亲自做调研和规划**，不能偷懒把任务全扔给子Agent：

| 步骤 | 动作 | 谁执行 |
|------|------|--------|
| 1. 调研 | 用 `SearchWeb`/`ReadFile`/`Glob`/`Grep` 查询项目状态和当日市场背景；可用 `Agent` 工具启动**探索型子Agent**做代码/文档预审查 | **总指挥亲自** |
| 2. 规划 | 设置 Todo List，明确每步做什么 | **总指挥亲自** |
| 3. 启动 | 亲手执行 Shell 命令启动 Kimi CLI 独立进程 | **总指挥亲自** |
| 4. 汇总 | 读取产物，汇总日报 | **总指挥亲自** |

**禁止行为**：
- ❌ 用 `Agent` 工具把核心分析任务（宏观/板块/个股/审核）整体委托给子Agent，自己什么都不做
- ❌ 不读产物文件就声称分析完成

#### 独立进程（Kimi CLI Agent）

你被总指挥通过 `kimi --agent-file ...` 启动后，**同样要遵守纪律一和纪律二**：

| 步骤 | 动作 |
|------|------|
| 1. 调研 | 先读取 `data/inputs/agent_input_*.json` 获取上下文，再查询项目文件 ，最后按需联网查询；可用 `Agent` 工具启动并行子任务 |
| 2. 规划 | 设置 Todo List（即使只有一项），明确分析步骤 |
| 3. 执行 | 调用 `service.py` 中的函数完成分析 |
| 4. 交付 | 将产物写入 `data/products/`，更新进度文件 |

**禁止行为**：
- ❌ 不读取输入上下文就直接执行分析
- ❌ 不设置 Todo List 就调用 service 函数

---

## 调研产物规范

调研完成后，必须留下可追溯的产物：

| 产物类型 | 写入路径 | 内容要求 |
|---------|---------|---------|
| 调研摘要 | `data/progress/research_YYYY-MM-DD.json` | 调研范围、关键发现、数据源 |
| 执行计划 | `data/progress/plan_YYYY-MM-DD.md` | Todo List 的 Markdown 备份 |
| 外部查询 | `data/tmp/web_search_*.json` | SearchWeb 结果摘要 |

如果不涉及具体日期，使用 `data/progress/research_general_{timestamp}.json`。

---

## 代码层检查（运行时提示）

`entry.py` 和 `orchestrator.py` 启动时会检查：

```python
# 伪代码
if not research_file.exists():
    print("⚠️ 工作流纪律：未检测到调研产物。建议先执行调研再启动分析。")
if not plan_file.exists():
    print("⚠️ 工作流纪律：未检测到规划文件。建议先设置 Todo List。")
```

**注意**：代码层仅做提示，不做阻断——因为某些紧急修复场景可能需要跳过调研。但分析类任务**必须遵守**。

---

## 违反纪律的后果

违反以上纪律的行为会被记录到 `data/summary/agent-quality-playbook.md`：

| 错误键 | 含义 |
|--------|------|
| `skip_research_before_action` | 未调研就直接动手 |
| `skip_todo_before_execution` | 未设置 Todo List 就执行 |
| `delegate_without_supervision` | 总指挥把任务整体委托给子Agent，自己不调研不规划 |
| `subagent_skip_input_context` | 独立进程未读取输入上下文就执行 |

同一错误键累计 3 次后，固定处理流程写入 `data/summary/repeated-error-playbook.md`。
