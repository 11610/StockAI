# StockAI LangGraph 架构方案 v5.0

> **状态**: 设计稿，待实现  
> **日期**: 2026-05-24  
> **前序版本**: v4.1  
> **核心变化**: Orchestrator 从 AI 角色变为 Python StateGraph；门控从 AI 主动调用变为图节点强制执行；LLM 调用从 Kimi CLI 交互变为 API 调用  
> **设计原则**: 简单、确定性、不添加 v4.1 未提及的功能

---

## 一、核心设计原则

### 1.1 与 v4.1 的关系

本方案是 v4.1 的 **LangGraph 化重构**，不是新增功能版。所有业务逻辑（S1-S8 流程、L1/L2/L3 三级验证、Q1-Q5 模板要求）与 v4.1 保持一致，变化的是**执行控制层**。

### 1.2 三个核心变化

| 维度 | v4.1 | v5.0 (LangGraph) |
|------|------|-----------------|
| **调度器** | AI 在对话中扮演 Orchestrator | Python `StateGraph` 编译执行 |
| **门控执行** | AI "主动"调用 template_gate | 图节点**强制**执行，AI 无法跳过 |
| **LLM 调用** | Kimi CLI 内置交互 | 通过 Kimi API / OpenAI 兼容 API |
| **重试控制** | AI 自主决定重试 | 图条件边控制，最多 3 次硬限制 |
| **状态管理** | RALPH.json + AI 维护 | LangGraph `checkpointer` 自动持久化 |

### 1.3 不添加的新功能

以下功能**不在本版本范围内**：
- 不引入新的 Stage 或 Tier
- 不修改 Q1-Q5 模板内容
- 不增加新的数据验证级别（保持 L1/L2/L3）
- 不引入 LangSmith 等可观测性工具（如有需要后续再加）
- 不引入复杂的多图编排（如 Parent Graph 管理多个独立流水线）

---

## 二、LangGraph 状态定义

```python
from typing import TypedDict, Annotated, List, Dict, Any
from operator import add

class GateResult(TypedDict):
    """单阶段门控结果"""
    status: str           # "PASS" / "FAIL" / "WARN"
    stage: str
    tier: str
    errors: List[str]
    warnings: List[str]
    checked_at: str

class VerifyRecord(TypedDict):
    """单字段三级验证记录"""
    field: str
    l1_value: Any
    l2_value: Any
    l3_value: Any
    verify_level: str     # "L1" / "L2" / "L3"
    l2_sources: List[str]
    l3_url: str

class StockAIState(TypedDict):
    """
    LangGraph 全局状态。
    每次节点执行后更新，checkpointer 自动持久化。
    """
    # 基础信息
    date: str
    session_id: str

    # 流水线进度
    current_stage: str    # "S1" / "S2" / ... / "done"
    current_tier: str     # 当前 Stage 内 Tier/Step

    # 产物（v4.1 的 data/products/{DATE}/ 映射到内存）
    products: Dict[str, Any]
    # { "S1": {...}, "S2": {...}, "S3": {...}, ... }

    # 门控结果（累积）
    gate_results: Annotated[List[GateResult], add]

    # 重试计数（按 stage_tier）
    retry_counts: Dict[str, int]

    # 三级验证状态
    verify_records: Annotated[List[VerifyRecord], add]

    # 用户介入队列
    pending_interventions: List[Dict[str, Any]]

    # 配置（模型选择、温度等）
    config: Dict[str, Any]
```

**关键设计**：
- `products` 字段在图中流转，同时在每个 Stage 完成后写入文件系统（与 v4.1 产物路径兼容）
- `gate_results` 使用 `Annotated[..., add]` 累加，保留完整审计历史
- `retry_counts` 由图节点硬编码维护，AI 无法篡改

---

## 三、主图架构

### 3.1 图结构

```
[init] ──→ [s1] ──→ [gate] ──→(PASS)──→ [s2] ──→ [gate] ──→(PASS)──→ [s3]
              ↑                    │                  │
              └────(FAIL,retry<3)──┘                  └────(FAIL,retry<3)──┘
                                   │
                                   └──(FAIL,retry>=3)──→ [user_interrupt]

[s3] ──→ [gate] ──→(PASS)──→ [s4] ──→ [gate] ──→(PASS)──→ [s5]
  ↑       │                   │                  │
  └───────┘                   └────(FAIL,retry<3)──┘
                                │
                                └──(FAIL,retry>=3)──→ [user_interrupt]

[s5] ──→ [gate] ──→(PASS)──→ [s6] ──→ [gate] ──→(PASS)──→ [s7]
  ↑       │                                │
  └───────┘                                └──(FAIL,retry>=3)──→ [user_interrupt]

[s7] ──→ [gate] ──→(PASS)──→ [s8] ──→ [end]
  ↑       │
  └───────┘

[user_interrupt] ──→(user_continue)──→ [next_stage]
               └──→(user_abort)──────→ [end]
```

### 3.2 节点清单（14 个）

| 节点 | 类型 | 职责 | 对应 v4.1 |
|------|------|------|----------|
| `init` | Python | 初始化状态、加载配置、检查断点 | Orchestrator 启动自检 |
| `s1` | LLM | 加载 macro-analyst prompt，生成 S1 报告 | S1 macro_analyst |
| `s2` | LLM | 加载 sector-scout prompt，生成 S2 报告 | S2 sector_scout |
| `s3` | 子图 | 个股筛选（内部并行分析多只股票） | S3 stock_picker + 子Agent |
| `s4` | Python | 纯 Python 计算引擎，复现利润预测和目标价 | S4 calc_verifier |
| `s5` | 子图 | 风险审核（内部分组并行） | S5 stock_reviewer + 子Agent |
| `s6` | 子图 | Fresh Context 反向审计（独立上下文） | S6 fresh_context_auditor |
| `s7` | LLM | 回测验证（T+1 触发） | S7 backtest_feedback |
| `s8` | Python | 整合全部产物生成最终报告 | S8 report_generator |
| `gate` | Python | **通用门控节点**：检查当前 stage 产物，决定路由 | template_gate.py |
| `user_interrupt` | Python | 暂停执行，等待用户决策 | 用户介入点 |
| `end` | Python | 清理状态、生成执行摘要 | 流水线结束 |

### 3.3 条件边路由函数

```python
def route_after_gate(state: StockAIState) -> str:
    """
    门控后的统一路由逻辑。
    所有 stage 后的 gate 节点共用此函数。
    """
    stage = state["current_stage"]
    # 取最后一条门控结果
    last_gate = state["gate_results"][-1]

    if last_gate["status"] == "PASS":
        return "continue"

    # FAIL 或 WARN（WARN 视为需重试）
    retry_key = f"{stage}_{state.get('current_tier', 'default')}"
    retry_count = state["retry_counts"].get(retry_key, 0)

    if retry_count < 3:
        return "retry"
    else:
        return "interrupt"


def route_after_interrupt(state: StockAIState) -> str:
    """用户介入后的路由"""
    intervention = state["pending_interventions"][-1]
    if intervention["decision"] == "continue":
        return "continue"
    return "abort"
```

### 3.4 图构建代码（示意）

```python
from langgraph.graph import StateGraph, END

workflow = StateGraph(StockAIState)

# 注册节点
workflow.add_node("init", init_node)
workflow.add_node("s1", s1_node)
workflow.add_node("s2", s2_node)
workflow.add_node("s3", s3_subgraph)
workflow.add_node("s4", s4_node)
workflow.add_node("s5", s5_subgraph)
workflow.add_node("s6", s6_subgraph)
workflow.add_node("s7", s7_node)
workflow.add_node("s8", s8_node)
workflow.add_node("gate", gate_node)
workflow.add_node("user_interrupt", user_interrupt_node)

# 入口
workflow.set_entry_point("init")

# 固定边
workflow.add_edge("init", "s1")

# Stage → gate（所有 stage 统一）
for stage in ["s1", "s2", "s3", "s4", "s5", "s6", "s7"]:
    workflow.add_edge(stage, "gate")

# gate 条件分支
workflow.add_conditional_edges(
    "gate",
    route_after_gate,
    {
        "continue": "next_stage",   # 动态路由，见下文
        "retry": "current_stage",   # 动态路由回当前 stage
        "interrupt": "user_interrupt"
    }
)

# user_interrupt 条件分支
workflow.add_conditional_edges(
    "user_interrupt",
    route_after_interrupt,
    {
        "continue": "next_stage",
        "abort": END
    }
)

# 最后 gate → s8 → end
workflow.add_edge("gate", "s8")
workflow.add_edge("s8", END)

# 编译（启用检查点）
app = workflow.compile(checkpointer=MemorySaver())
```

**注**：`"next_stage"` 和 `"current_stage"` 是伪代码，实际实现中需要一个小型路由表映射 stage 到节点名。LangGraph 的 Command API（2025-2026 新增）允许节点返回 `Command(goto=...)` 实现动态路由。

---

## 四、子图设计

### 4.1 S3 子图：个股筛选（并行分析）

```
输入: state["products"]["S2"] 的候选池 + S1/S2 摘要
    │
    ▼
[s3_split] ──→ Send("s3_analyze", stock_1)
           ──→ Send("s3_analyze", stock_2)
           ──→ Send("s3_analyze", stock_3)
           ...（每批 3 只）
    │
    ▼
[s3_merge] ←── 收集所有 s3_analyze 结果
    │
    ▼
输出: state["products"]["S3"]
```

**节点职责**：
- `s3_split`: 从 S2 产物中提取候选股票列表，拆分为批次
- `s3_analyze`: 对单只股票调用 LLM（加载 stock-picker prompt），返回分析结果
- `s3_merge`: 合并所有并行结果，生成统一 stock.json，写入文件

**关键设计**：
- 每个 `s3_analyze` 是独立的 LLM 调用，上下文隔离（等效于 v4.1 的子 Agent）
- 不创建真正的子进程，而是 LangGraph 的 `Send` 并行调度

### 4.2 S5 子图：风险审核（分组并行）

```
输入: S3/S4 产物 + S1/S2 摘要
    │
    ▼
[s5_split] ──→ Send("s5_group_a", modules_1_4)
           ──→ Send("s5_group_b", modules_5_8)
    │
    ▼
[s5_merge] ←── 收集两组结果
    │
    ▼
输出: state["products"]["S5"]
```

- `s5_group_a`: 审核 Module 1-4
- `s5_group_b`: 审核 Module 5-8
- `s5_merge`: 合并为 review.json

### 4.3 S6 子图：Fresh Context 审计（独立上下文）

```
输入: kit（原始事实 + S5 结论，无推理过程）
    │
    ▼
[s6_audit] ──→ 独立 LLM 调用（新 message list，无历史上下文）
    │           加载 fresh-context-auditor prompt
    │
    ▼
输出: state["products"]["S6"]
```

- `s6_audit` 是单节点子图
- **上下文隔离**：调用 LLM 时传入全新的 `messages` 列表，不携带父图的对话历史（等效于 v4.1 的物理隔离）

---

## 五、节点详细设计

### 5.1 通用 LLM 节点模式

所有 AI 分析节点（s1, s2, s3_analyze, s5_group_a, s5_group_b, s6_audit, s7）遵循统一模式：

```python
from langchain_core.messages import SystemMessage, HumanMessage

def llm_analysis_node(state: StockAIState, prompt_file: str, output_key: str) -> dict:
    """
    通用 LLM 分析节点模板。

    1. 读取 prompt 文件
    2. 从 state 提取上游摘要/数据
    3. 调用 LLM API
    4. 解析输出，提取结构化数据
    5. 写入文件系统（兼容 v4.1 路径）
    6. 更新 state.products
    7. 返回 state 更新
    """
    # 1. 读取 prompt
    with open(prompt_file, 'r', encoding='utf-8') as f:
        system_prompt = f.read()

    # 2. 构建上下文（从 state 提取上游数据）
    context = build_context(state, output_key)

    # 3. 调用 LLM
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=context)
    ]
    response = llm_client.invoke(messages)

    # 4. 写入文件（兼容 v4.1 产物路径）
    product_path = f"data/products/{state['date']}/{output_key}.json"
    save_product(response.content, product_path)

    # 5. 更新 state
    return {
        "products": {output_key: parse_product(response.content)},
        "current_stage": output_key
    }
```

### 5.2 gate 节点（核心变化）

```python
def gate_node(state: StockAIState) -> dict:
    """
    通用门控节点。
    与 v4.1 的 template_gate.py 共用检查规则，但由图强制执行。
    """
    stage = state["current_stage"]
    tier = state.get("current_tier", "default")
    product = state["products"].get(stage)

    if not product:
        return {
            "gate_results": [{
                "status": "FAIL",
                "stage": stage,
                "tier": tier,
                "errors": [f"产物 {stage} 不存在"]
            }]
        }

    # 调用与 v4.1 相同的检查逻辑
    result = template_gate.check(product, tier, stage)

    # 更新重试计数
    retry_key = f"{stage}_{tier}"
    retry_count = state["retry_counts"].get(retry_key, 0)

    return {
        "gate_results": [result],
        "retry_counts": {retry_key: retry_count + 1} if result["status"] != "PASS" else {}
    }
```

**关键变化**：
- v4.1：AI 生成后"主动"调用 template_gate，可能跳过
- v5.0：图结构**保证** gate 节点在每次 stage 后执行，AI 无法绕过

### 5.3 user_interrupt 节点

```python
from langgraph.types import interrupt

def user_interrupt_node(state: StockAIState) -> dict:
    """
    用户介入节点。
    使用 LangGraph 内置 interrupt API（2025-2026 新增）。
    """
    last_gate = state["gate_results"][-1]
    stage = state["current_stage"]

    # 暂停图执行，等待用户输入
    decision = interrupt({
        "type": "gate_fail_max_retry",
        "stage": stage,
        "gate_result": last_gate,
        "message": f"{stage} 门控连续 3 次失败。请决定：\n"
                   f"1. [continue] 忽略错误，继续下一阶段\n"
                   f"2. [abort] 终止流水线\n"
                   f"3. 手动修改产物后回复 [continue]"
    })

    return {
        "pending_interventions": [{
            "stage": stage,
            "decision": decision,
            "timestamp": datetime.now().isoformat()
        }]
    }
```

---

## 六、L1/L2/L3 三级验证在图中的流转

v4.1 的三级验证体系在 LangGraph 中通过状态字段自然表达：

```
S1/S2/S3 分析节点生成内容
    │
    ├── 分析中的每个数据字段自动记录到 state["verify_records"]
    │   - l1_value: AI 推理值
    │   - verify_level: "L1"
    │
    ▼
gate 节点检查（含 L1 合理性校验，如 PE 范围）
    │
    ▼
S3 入选标的核心数据触发 L2
    │
    ├── SearchWeb 节点（或 LLM 节点内调用 search 工具）
    │   - l2_value: 搜索结果
    │   - verify_level: "L2"
    │
    ▼
差异>阈值 或 关键决策数据触发 L3
    │
    ├── Playwright 节点（Python 调用 playwright）
    │   - l3_value: 页面提取数据
    │   - verify_level: "L3"
    │
    ▼
数据进入产物，标注最终 verify_level
```

**关键设计**：
- L1 标注在 LLM 节点内完成（AI 生成时自动标注 `[L1-未验证]`）
- L2 升级在 gate 节点或专用 verify 节点中完成
- L3 触发由 gate 节点判断（满足 v4.1 的 13.6.1 条件时触发）
- 所有验证记录自动累积到 `state["verify_records"]`，最终写入产物

---

## 七、与 v4.1 的变更对照

### 7.1 架构层面

| 变更项 | v4.1 | v5.0 | 原因 |
|--------|------|------|------|
| Orchestrator | AI 角色（system prompt） | Python StateGraph | 确定性控制 |
| 执行环境 | Kimi CLI 交互对话 | Python 进程 + API | 门控可强制执行 |
| 门控触发 | AI "主动"调用 | 图节点强制执行 | 消除 AI 跳步风险 |
| 重试控制 | AI 自主决定 | 条件边硬编码（max=3） | 防止无限重试 |
| 状态管理 | RALPH.json + AI 维护 | LangGraph checkpointer | 自动持久化，AI 不可伪造 |
| 用户介入 | 文本提示等待 | `interrupt()` API | 标准化人机交互 |
| LLM 调用 | CLI 内置 | `llm_client.invoke()` | 脱离 CLI 绑定 |
| 子 Agent | Agent 工具启动独立实例 | 子图 + 独立 LLM 调用 | 等效隔离，更轻量 |

### 7.2 目录结构变更

```
StockAI/
├── prompts/                           # 原 .kimi/prompts/，去 Kimi 绑定
│   ├── daily-commander.md             # （保留，供参考）
│   ├── macro-analyst.md
│   ├── sector-scout.md
│   ├── stock-picker.md
│   ├── calc-verifier.md
│   ├── stock-reviewer.md
│   ├── fresh-context-auditor.md
│   ├── backtest-feedback.md
│   └── sub-agent/
│       ├── stock-batch-analyst.md
│       ├── module-group-a.md
│       ├── module-group-b.md
│       └── fresh-context-kit.md
│
├── orchestrator/                      # 【新增】LangGraph 主程序
│   ├── __init__.py
│   ├── graph.py                       # StateGraph 定义与编译
│   ├── state.py                       # StockAIState TypedDict
│   ├── nodes/                         # 节点实现
│   │   ├── __init__.py
│   │   ├── init.py                    # init 节点
│   │   ├── s1_macro.py                # S1 节点
│   │   ├── s2_sector.py               # S2 节点
│   │   ├── s3_stock.py                # S3 子图入口
│   │   ├── s4_calc.py                 # S4 节点（纯 Python）
│   │   ├── s5_review.py               # S5 子图入口
│   │   ├── s6_fresh.py                # S6 子图入口
│   │   ├── s7_backtest.py             # S7 节点
│   │   ├── s8_report.py               # S8 节点（纯 Python）
│   │   ├── gate.py                    # 通用门控节点
│   │   └── user_interrupt.py          # 用户介入节点
│   ├── subgraphs/                     # 子图定义
│   │   ├── __init__.py
│   │   ├── s3_stock_subgraph.py       # S3 并行分析子图
│   │   ├── s5_review_subgraph.py      # S5 分组审核子图
│   │   └── s6_fresh_subgraph.py       # S6 独立审计子图
│   └── routing.py                     # 条件边路由函数
│
├── agent_runtime/                     # （保留，与 v4.1 基本一致）
│   ├── schemas/
│   ├── data_layer/
│   ├── ralph/                         # RALPH 适配层（兼容 v4.1 格式）
│   └── checkpoint.py                  # （简化，LangGraph 内置 checkpoint）
│
├── tools/                             # （保留，与 v4.1 基本一致）
│   ├── template_gate.py               # 检查规则（与 v4.1 共用）
│   ├── extract_outputs.py
│   ├── incremental_pipeline.py
│   ├── auto_scheduler.py
│   └── discipline_checker.py
│
├── 审计/                              # （保留）
│
├── llm_client.py                      # 【新增】LLM API 调用封装
├── run.py                             # 【新增】入口脚本：python run.py --date 2026-05-24
├── .env                               # API Key 配置
├── requirements.txt                   # +langgraph, +langchain-core
│
└── data/                              # （保留，与 v4.1 完全一致）
    ├── products/
    ├── ralph/
    ├── checkpoint/                    # LangGraph checkpointer 默认存储
    ├── feedback/
    ├── cache/
    └── backtest/
```

### 7.3 删除的目录/文件

- `.kimi/` → 改为 `prompts/`（prompt 内容不变，去 Kimi CLI 绑定）
- `agent_runtime/checkpoint.py` → 功能由 LangGraph `checkpointer` 替代，但保留 RALPH 格式兼容层
- `agent_runtime/ralph/state_manager.py` → 简化，RALPH 数据从 LangGraph state 导出

---

## 八、技术栈

| 层级 | 技术 | 版本 | 说明 |
|------|------|------|------|
| 语言 | Python | 3.10+ | |
| 工作流 | langgraph | ^0.3 | StateGraph + checkpointer |
| 消息类型 | langchain-core | ^0.3 | Message 类型定义 |
| LLM 调用 | openai SDK / Kimi SDK | 最新 | 通过 API 调用 |
| 数据验证 | Pydantic | 2.x | 产物 Schema |
| 配置 | python-dotenv | 1.x | 环境变量 |
| Markdown | mistletoe | 最新 | AST 解析 |
| 浏览器 | playwright | 最新 | L3 深度核实（Python 层调用） |
| 日志 | loguru | 最新 | |
| 测试 | pytest | 7.x+ | |

---

## 九、关键实现要点

### 9.1 LLM Client 设计

```python
# llm_client.py

from openai import OpenAI
import os

class LLMClient:
    """
    兼容 Kimi API（OpenAI 兼容格式）。
    支持模型切换、温度设置、重试机制。
    """
    def __init__(self):
        self.client = OpenAI(
            api_key=os.getenv("KIMI_API_KEY"),
            base_url="https://api.moonshot.cn/v1"
        )
        self.model = os.getenv("MODEL", "kimi-k2-5")
        self.temperature = float(os.getenv("TEMPERATURE", "0.3"))

    def invoke(self, messages, tools=None):
        return self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            tools=tools
        )
```

### 9.2 与 v4.1 产物的兼容性

v5.0 的产物文件格式（JSON Schema、目录结构）与 v4.1 **完全一致**。这意味着：
- v4.1 生成的产物可以被 v5.0 读取继续执行
- v5.0 生成的产物可以被 v4.1 的人工流程读取
- `data/products/{DATE}/` 和 `reports/{DATE}/` 路径不变

### 9.3 断点恢复

LangGraph 的 `checkpointer` 自动在每个节点后保存状态。恢复执行：

```python
# 从上次 checkpoint 恢复
config = {"configurable": {"thread_id": "session_20260524"}}
app.invoke(None, config=config)  # 自动从断点继续
```

### 9.4 运行方式

```bash
# 完整流水线
python run.py --date 2026-05-24

# 从断点恢复
python run.py --date 2026-05-24 --resume

# 单 Stage 调试（指定起点）
python run.py --date 2026-05-24 --start S3

# YOLO 模式（自动批准 user_interrupt，无人值守）
python run.py --date 2026-05-24 --yolo
```

---

## 九（续）、LangChain 组件增强（可选引入）

以下 LangChain 复杂组件在特定场景下有价值，保持按需引入、不强制全用的原则。

### 9.5 Tool Binding（bind_tools）——让 AI 节点自主调用工具

**适用场景**：S3 深度分析、S5 风险审核等需要 AI 自主决定"什么时候搜索、什么时候核实"的节点。

**设计**：

```python
from langchain_core.tools import tool
from langchain_core.messages import ToolMessage

@tool
def search_web(query: str) -> str:
    """SearchWeb 工具：搜索实时金融数据"""
    # 调用搜索 API 或缓存
    return search_cache.get_or_search(query)

@tool
def browser_snapshot(url: str) -> str:
    """Playwright 工具：访问页面获取数据"""
    # 调用 Playwright
    return playwright_client.snapshot(url)

# S3 分析节点绑定工具
def s3_analyze(state: S3SubState) -> dict:
    llm_with_tools = llm_client.bind_tools([search_web, browser_snapshot])

    messages = build_messages(state, "prompts/stock-picker.md")
    response = llm_with_tools.invoke(messages)

    # LangChain 自动处理 tool calls：
    # 1. LLM 决定调用 search_web("贵州茅台 PE 东方财富")
    # 2. 工具执行，结果以 ToolMessage 返回
    # 3. LLM 继续生成分析
    # 4. 最终输出分析文本

    return {"analysis": response.content}
```

**与 v4.1 的对应**：
- v4.1：AI 在对话中自行决定调用 SearchWeb / browser（依赖自觉性）
- v5.0 + Tool Binding：LLM 通过 `bind_tools` 在生成过程中自动调用工具，调用记录可被 LangGraph 追踪，AI 无法"假装调用"

**保持简洁的原则**：
- 只在需要 AI 自主决策的节点使用（S3、S5、S6）
- 纯执行节点（S4 计算、S8 报告、gate 门控）不使用

### 9.6 ChatPromptTemplate —— Prompt 管理

**适用场景**：所有 LLM 节点，统一管理 system prompt + 上下文变量 + few-shot 示例。

```python
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

s1_prompt = ChatPromptTemplate.from_messages([
    ("system", "{system_prompt}"),           # 从文件加载
    ("human", "{context}"),                   # 上游摘要
    MessagesPlaceholder(variable_name="history"),  # 可选：历史修正记录
])

# 渲染时填充变量
messages = s1_prompt.invoke({
    "system_prompt": load_prompt("prompts/macro-analyst.md"),
    "context": build_context(state),
    "history": load_feedback_history("S1")
})
```

**价值**：比手动字符串拼接更规范，变量缺失时自动报错。

### 9.7 PydanticOutputParser —— 结构化输出

**适用场景**：extract_outputs 的 LLM 兜底提取、S4 计算引擎的参数解析。

```python
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel

class StockAnalysis(BaseModel):
    code: str
    pe: float
    pb: float
    target_price: float
    risk_level: str
    verify_level: str  # L1/L2/L3

parser = PydanticOutputParser(pydantic_object=StockAnalysis)

# LLM 被强制输出 JSON 格式，自动解析为 Pydantic 对象
structured_output = llm.with_structured_output(StockAnalysis).invoke(messages)
```

**价值**：减少正则提取的脆弱性，类型安全，与 `agent_runtime/schemas/` 天然对接。

---

## 十、未解决的问题（实现时再定）

1. **L2 SearchWeb / L3 Playwright 的工具调用方式**：
   - 方案 A：LLM 节点内通过 `tools` 参数让 LLM 自行调用 search/browser（ReAct 模式）
   - 方案 B：Python 节点直接调用 search API / Playwright，结果传给 LLM
   - 实现时根据 Kimi API 的 tool calling 支持程度选择

2. **S3/S5 子图的并行度**：
   - LangGraph 默认并行所有 `Send`，但 LLM API 有速率限制
   - 实现时需要加 semaphore 控制并发数

3. **user_interrupt 的交互方式**：
   - 方案 A：命令行交互（`input()`）
   - 方案 B：写入文件后阻塞等待文件修改
   - 方案 C：Web UI（超出本版本范围）

---

## 十一、总结

v5.0 的核心变化只有一句话：**把 v4.1 中依赖 AI 自觉性的控制流，改为 LangGraph 编译状态机强制执行**。

业务逻辑（S1-S8、Q1-Q5、L1/L2/L3）完全不变，prompt 模板完全不变，产物格式完全不变。变化的是：
- Orchestrator 从 AI 角色 → Python 程序
- 门控从 AI 主动 → Python 强制
- 重试从 AI 自主 → 图条件边硬编码
- 状态从 AI 维护 → checkpointer 自动持久化

这个重构解决了 v4.1 最核心的可执行性问题：**AI 不一定会执行**。
