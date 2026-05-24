# StockAI 多Agent自动编排架构方案 v4.1（三级数据验证体系重构版）

> **状态**: 生产就绪版，可直接用于AI逐步生成实现
> **日期**: 2026-05-24
> **前序版本**: v4.0（经深度多Agent反向审核，重构数据验证体系 + 深化LangChain/LangGraph评估）
> **核心原则**: AI角色层与工具脚本层分离 + 子Agent隔离关键任务 + 文件系统持久化 + 单会话内完成 + **L1/L2/L3三级数据验证**
> **执行模式**: AI在当前对话中扮演Orchestrator逐Stage调度；工具脚本辅助检查与提取；子Agent处理需隔离的任务；**数据验证走L1→L2→L3升级链路**

---

## 一、版本说明与文档定位

本文档是 AI 生成实现的**唯一权威蓝图**。所有代码、配置、产物的生成必须与此文档保持一致。

**与 v3.0 的关键差异**:
1. **S6改为子Agent模式**: 从"强制跨会话"改为"通过Agent工具启动子Agent"，在同一Kimi CLI对话内完成，子Agent获得独立上下文
2. **AI角色层与工具脚本层分离**: 明确Orchestrator是AI扮演的角色（不是Python类），Python脚本只负责数据/检查/管理
3. **移除LLMClient Python封装**: LLM调用由AI在对话中直接完成，Python不封装LLM交互
4. **修正S5与Q4模板映射**: S5=Q4主体(1-10,13-15)，S6=Q4 Step11独立审计轮，Step12 Python整合验证=自动化脚本
5. **边界标记轻量化**: XML标记改为可选增强，主分隔采用Markdown标题层级
6. **产物Schema宽松化**: 核心字段必填+扩展字段灵活，提升提取鲁棒性
7. **数据获取层重构（v4.0核心变更）**: 移除akshare/tushare，数据获取完全由AI通过SearchWeb/FetchURL完成；Python层改为搜索缓存、数据提取辅助、交叉验证
8. **Service基类修正保持角色**: 修正时不切换system prompt，保持原角色上下文
9. **Stage内子Agent并行明确化**: 明确S3批量、S5分组、S6审计使用子Agent
10. **LangChain/LangGraph评估附录（v4.0）**: 明确当前不推荐，预留迁移路径
11. **数据验证体系升级为L1/L2/L3三级（v4.1核心变更）**: L1 AI推理生成假设 → L2 SearchWeb审核（东方财富/同花顺）→ L3 Playwright深度核实；Appendix C评估结论更新为"当前不推荐，但中期可引入混合架构"

---

## 二、架构总览与场景对齐

### 2.1 核心场景认知（v4.0新增）

用户的实际工作场景：

```
用户在 Kimi CLI 中输入 "分析今日行情"
    │
    ▼
Kimi（AI）加载 Orchestrator 系统提示词
    │
    ├── AI在当前对话中切换角色，逐Stage生成Markdown报告
    ├── AI调用 Python 工具脚本（门控/提取/数据获取）
    ├── AI通过 Agent 工具启动子Agent处理隔离任务
    └── 全部产物写入文件系统
```

**三层架构**:

| 层级 | 执行者 | 职责 | 代表组件 |
|------|--------|------|---------|
| **AI角色层** | Kimi（当前对话中的AI） | 角色扮演、报告生成、决策判断、工具调用、子Agent调度、**L1推理/L2搜索/L3浏览器核实** | Orchestrator、S1-S8各角色 |
| **子Agent层** | Kimi Agent工具启动的独立实例 | 上下文隔离任务、批量并行处理 | S3批量分析Agent、S5分组Agent、S6 Fresh Context Agent |
| **工具脚本层** | 本地Python脚本 | **数据缓存与验证**、产物提取、门控检查、状态管理、断点保存 | template_gate.py、extract_outputs.py、data_layer、ralph |

**数据验证三层体系（v4.1新增）**：

| 级别 | 名称 | 执行者 | 工具 | 用途 | 可信度 |
|------|------|--------|------|------|--------|
| **L1** | AI推理 | Kimi AI | 模型内嵌知识 | 定性框架、行业认知、商业模式分析 | 基础，需验证 |
| **L2** | SearchWeb审核 | Kimi AI | SearchWeb（东方财富/同花顺等） | 实时行情、财务数据、公告验证 | 较高 |
| **L3** | Playwright深度核实 | Kimi AI | browser_* MCP工具 | 关键决策数据交互式页面核实 | 最高 |

**关键边界**:
- AI角色层不直接执行Python代码（除了通过工具调用）
- Python脚本不直接调用LLM（除了extract_outputs的LLM兜底，需明确说明）
- 子Agent层与AI角色层的通信通过**文件系统**（产物文件）和**返回值**完成
- **数据可信度升级规则**: [L1-未验证] → L2审核通过 → [L2-已审核] → L3核实通过 → [L3-已确认]

**关键边界**:
- AI角色层不直接执行Python代码（除了通过工具调用）
- Python脚本不直接调用LLM（除了extract_outputs的LLM兜底，需明确说明）
- 子Agent层与AI角色层的通信通过**文件系统**（产物文件）和**返回值**完成

### 2.2 八阶段流水线架构图

```
用户输入: "分析今日行情"
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                    AI角色层 — Orchestrator（总指挥）                          │
│  状态机: idle → S1_MACRO → S2_SECTOR → S3_STOCK → S4_CALC → S5_REVIEW    │
│          → S6_FRESH → S7_BACKTEST → S8_REPORT → done                        │
│  执行者: Kimi在当前对话中切换system prompt扮演各角色                          │
│  调度方式: 串行Stage（必须），子Agent并行（按需）                             │
└─────────────────────────────────────────────────────────────────────────────┘
    │
    ├── S1: macro_analyst ──────────────────→ data/products/{DATE}/macro.json
    │       AI在当前对话串行执行（Tier1→Tier2→Tier3→Tier4）
    │       每Tier后调用template_gate.py检查 → FAIL则该Tier重做
    │
    ├── S2: sector_scout ───────────────────→ data/products/{DATE}/sector.json
    │       AI在当前对话串行执行
    │       每Tier后调用template_gate.py检查
    │
    ├── S3: stock_picker ───────────────────→ data/products/{DATE}/stock.json
    │       AI在当前对话串行执行（候选分块，每批3只）
    │       ⚡ 每批标的可启动子Agent并行分析（推荐）
    │       每Step后调用template_gate.py检查
    │
    ├── S4: calc_verifier ──────────────────→ data/products/{DATE}/calc_verify/{CODE}.json
    │       Python外部计算引擎（非AI角色）自动执行
    │       AI仅复核计算引擎输出的假设合理性
    │
    ├── S5: stock_reviewer ─────────────────→ data/products/{DATE}/review.json
    │       AI在当前对话串行执行（Tier1→Module1-8→审计门控→结论）
    │       ⚡ Module1-4和Module5-8可分两组子Agent并行
    │
    ├── S6: fresh_context_auditor ──────────→ data/products/{DATE}/fresh_context.json
    │       【子Agent模式】Orchestrator打包kit → 启动Agent工具 → 子Agent独立上下文审计
    │       子Agent完成后产物写回文件，Orchestrator读取后继续
    │
    ├── S7: backtest_feedback ──────────────→ data/products/{DATE}/feedback.json
    │       T+1日手动触发
    │
    └── S8: report ─────────────────────────→ reports/{DATE}/daily_report.md
            Python脚本整合全部产物 → 交付最终报告

    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      工具脚本层 — "马夫的鞭子"即时检查                          │
│  template_gate.py: Python函数，检查当前Tier/Step输出                          │
│  FAIL → AI重做该部分（阻塞），错误详情写入 data/feedback/                     │
│  PASS → 继续下一步                                                            │
│                                                                              │
│  extract_outputs.py: 报告→JSON产物提取（规则提取为主，LLM兜底为辅）            │
│  data_layer: **搜索缓存 + Playwright缓存 + 数据提取 + 交叉验证**              │
│  ralph/: 状态管理 + 渲染                                                      │
│  checkpoint/: 断点保存/恢复                                                   │
└─────────────────────────────────────────────────────────────────────────────┘

**数据验证链路（v4.1）**：
```
AI生成分析（L1 推理）
    │
    ▼
L2 SearchWeb 审核 ──→ 东方财富/同花顺搜索结果 ──→ 一致? ──→ [L2-已审核]
    │                                                    │
    不一致 ←─────────────────────────────────────────────┘
    │
    ▼
L3 Playwright 深度核实 ──→ browser_navigate + browser_snapshot
    │
    ├── 与L1/L2一致 ──→ [L3-已确认]
    └── 与L1/L2矛盾 ──→ 触发用户介入点 / 以L3为准降级L1
```
```

### 2.3 八阶段执行单元构成

| Stage | 角色 | 命名 | 执行单元数 | 执行者 | 子Agent? | 产物路径 |
|-------|------|------|----------|--------|---------|---------|
| S1 | macro_analyst | S1_MACRO | 1 | AI当前对话 | 否 | `data/products/{DATE}/macro.json` |
| S2 | sector_scout | S2_SECTOR | 5板块 | AI当前对话 | 否 | `data/products/{DATE}/sector.json` |
| S3 | stock_picker | S3_STOCK | 8候选分3批 | AI当前对话 | **推荐** | `data/products/{DATE}/stock.json` |
| S4 | calc_verifier | S4_CALC | 8只标的 | Python引擎 | 否 | `data/products/{DATE}/calc_verify/{CODE}.json` |
| S5 | stock_reviewer | S5_REVIEW | 1 | AI当前对话 | **可选** | `data/products/{DATE}/review.json` |
| S6 | fresh_context_auditor | S6_FRESH | 4个维度 | **子Agent** | **必须** | `data/products/{DATE}/fresh_context.json` |
| S7 | backtest_feedback | S7_BACKTEST | 1 | AI当前对话 | 否 | `data/products/{DATE}/feedback.json` |
| S8 | report | S8_REPORT | 1 | Python脚本 | 否 | `reports/{DATE}/daily_report.md` |

**子Agent使用规则**:
- **必须子Agent**: S6（Fresh Context需要上下文隔离）
- **推荐子Agent**: S3（每批标的独立分析，避免上下文污染）
- **可选子Agent**: S5（Module分组并行，加速生成）
- **不子Agent**: S1/S2/S4/S7/S8（单线程即可，或纯Python）

---

## 三、项目目录结构

```
StockAI/
├── AGENTS.md                          # Agent工作规则（含强制保存规则）
├── README.md                          # 项目说明（人类阅读）
├── requirements.txt                   # Python依赖
├── .env.example                       # 环境变量模板（API Key等，不提交git）
├── .gitignore                         # 忽略 .env, __pycache__, data/products/ 等
│
├── .kimi/                             # Kimi CLI 配置与Prompt模板
│   ├── config.toml                    # Kimi CLI 配置
│   └── prompts/                       # 【AI角色层】各角色系统提示词模板
│       ├── daily-commander.md         # 总指挥Orchestrator系统提示词
│       ├── macro-analyst.md           # S1 宏观分析师提示词
│       ├── sector-scout.md            # S2 板块侦察员提示词
│       ├── stock-picker.md            # S3 个股筛选员提示词
│       ├── calc-verifier.md           # S4 计算验算员提示词（AI复核用）
│       ├── stock-reviewer.md          # S5 风险审核员提示词
│       ├── fresh-context-auditor.md   # S6 反向审计员提示词
│       ├── backtest-feedback.md       # S7 回测反馈员提示词
│       └── sub-agent/                 # 【v4.0新增】子Agent专用提示词
│           ├── stock-batch-analyst.md # S3批量分析子Agent提示词
│           ├── module-group-a.md      # S5 Module 1-4 子Agent提示词
│           ├── module-group-b.md      # S5 Module 5-8 子Agent提示词
│           └── fresh-context-kit.md   # S6 Fresh Context kit模板
│
├── agent_runtime/                     # 【工具脚本层】运行时核心代码
│   ├── __init__.py
│   ├── schemas/                       # 产物JSON Schema（宽松核心字段）
│   │   ├── __init__.py
│   │   ├── macro_schema.py            # S1产物Schema
│   │   ├── sector_schema.py           # S2产物Schema
│   │   ├── stock_schema.py            # S3产物Schema
│   │   ├── review_schema.py           # S5产物Schema
│   │   ├── feedback_schema.py         # S7产物Schema
│   │   ├── calc_verify_schema.py      # S4产物Schema
│   │   └── report_schema.py           # S8产物Schema
│   ├── data_layer/                    # 【v4.x重构】数据获取层（搜索缓存+验证）
│   │   ├── __init__.py
│   │   ├── verify_store.py            # 极简数据存储（按日期+级别存取JSON）
│   │   └── verify_store.py            # 极简数据存储（按日期+级别存取JSON）
│   ├── ralph/                         # RALPH状态管理中心
│   │   ├── __init__.py
│   │   ├── state_manager.py           # RALPH.json读写 + 状态转换
│   │   └── renderer.py                # RALPH.json → RALPH.md渲染器
│   └── checkpoint.py                  # 断点保存/恢复
│
├── tools/                             # 工具脚本（被AI调用的Python脚本）
│   ├── template_gate.py               # 模板门控（Python函数调用）
│   ├── extract_outputs.py             # Markdown → JSON产物提取引擎
│   ├── incremental_pipeline.py        # 通用增量生成框架
│   ├── auto_scheduler.py              # 调度辅助（次日收盘提醒）
│   └── discipline_checker.py          # 执行纪律检查器
│
├── 审计/                              # 质量审计脚本
│   └── quality_gates/
│       ├── __init__.py
│       ├── q1_macro_gate.py           # Q1门控
│       ├── q2_sector_gate.py          # Q2门控
│       ├── q3_stock_gate.py           # Q3门控
│       ├── q4_review_gate.py          # Q4门控
│       ├── q5_backtest_gate.py        # Q5门控
│       ├── gate_checker.py            # 通用门控基底
│       └── pre_delivery_checklist.py  # 交付前总检
│
├── data/                              # 数据目录（gitignored）
│   ├── products/                      # 结构化产物
│   │   └── YYYY-MM-DD/
│   │       ├── macro.json
│   │       ├── sector.json
│   │       ├── stock.json
│   │       ├── calc_verify/
│   │       │   └── {stock_code}.json
│   │       ├── review.json
│   │       ├── fresh_context.json
│   │       ├── feedback.json
│   │       └── report_product.json
│   ├── ralph/                         # RALPH状态
│   │   └── {DATE}_RALPH.json
│   │   └── {DATE}_RALPH.md
│   ├── checkpoint/                    # 断点状态
│   │   └── {DATE}_checkpoint.json
│   ├── feedback/                      # 门控失败反馈
│   │   └── gate_fail_{stage}.json
│   ├── cache/                         # 数据缓存
│   └── backtest/                      # 回测数据
│       └── results/
│           ├── daily_analysis/
│           └── daily_feedback/
│               ├── feedback_adjustments.json
│               ├── feedback_summary.json
│               ├── recommendation_tracking.json
│               └── prediction_failures.jsonl
│
├── reports/                           # 人类可读报告（gitignored）
│   └── YYYY-MM-DD/
│       └── daily_report.md
│
├── 模板/                              # 分析模板（供AI参考）
│   ├── Q1_宏观方向_标准模板.md
│   ├── Q2_板块分析_标准模板.md
│   ├── Q2_板块评分_标准模板.md
│   ├── Q3_个股筛选_标准模板.md
│   ├── Q4_风险审核_标准模板_v2.md
│   └── Q5_回测验证_标准模板_V1.0.md
│
├── 金融分析知识库/                    # 投资框架知识库
│   └── ...
│
└── tests/                             # 测试目录
    ├── __init__.py
    ├── test_template_gate.py
    ├── test_extract_outputs.py
    ├── test_verify_store.py
    ├── test_verify_store.py
    ├── test_data_extractor.py
    ├── test_schemas.py
    ├── test_ralph_state.py
    └── fixtures/
        ├── sample_macro_product.json
        └── sample_macro_report.md
```

**目录结构变更说明（v3.0→v4.0）**:
- ❌ 删除 `agent_runtime/llm_layer/`（LLMClient、PromptBuilder、ResponseParser、ConversationManager移出Python层）
- ❌ 删除 `agent_runtime/daily_commander/`（Orchestrator不是Python类，AI角色提示词移至 `.kimi/prompts/`）
- ❌ 删除 `agent_runtime/services/`（Service不是Python类，AI角色的提示词和流程在文档中定义）
- ✅ 新增 `.kimi/prompts/sub-agent/`（子Agent专用提示词）
- ✅ 简化 `tests/`（移除test_orchestrator.py、test_llm_layer.py等不适用的测试）

---

## 四、技术栈

| 层级 | 技术/工具 | 版本要求 | 说明 |
|------|----------|---------|------|
| 语言 | Python | 3.9+ | 工具脚本层 |
| 数据验证 | Pydantic | 2.x | 产物Schema（宽松校验） |
| 配置管理 | python-dotenv | 1.x | 从 `.env` 加载 API Key |
| 数据获取 | **AI SearchWeb** | 内置 | **L2审核层：市场数据/财务数据/政策新闻（东方财富/同花顺等）** |
| 数据获取 | **AI FetchURL** | 内置 | **辅助查询：公告/研报/网页** |
| **数据获取** | **AI browser_*** | **MCP** | **L3深度核实层：Playwright浏览器自动化深度核实** |
| Markdown解析 | mistletoe | 最新 | AST解析（extract_outputs用） |
| 日志 | loguru | 最新 | 结构化日志 |
| 测试 | pytest | 7.x+ | 单元测试与集成测试 |
| **AI环境** | **Kimi CLI** | 最新 | 对话执行环境 |
| **AI工具** | **SearchWeb / FetchURL / sequentialthinking / Agent / browser_*** | 内置/MCP | 联网搜索、深度思考、子Agent、**浏览器自动化** |
| 版本控制 | git | 2.x+ | 产物与代码版本控制 |

**注意**: v4.1明确**当前不引入**LangChain/LangGraph，但建议**中期引入混合架构**（详见附录C）。L3 Playwright深度核实的工具链复杂度增加了LangGraph的吸引力。

---

## 五、三层职责详细定义

### 5.1 AI角色层（Kimi当前对话）

**Orchestrator（总指挥）职责**:
1. 接收用户指令（"分析今日行情"）
2. 执行启动自检（时间、数据源、断点检查）
3. 按S1→S8顺序调度各Stage
4. 为每个Stage加载对应的系统提示词
5. 生成/接收上游摘要，传递给下游Stage
6. 在关键节点调用Python工具脚本（template_gate、extract_outputs）
7. 在需要时启动子Agent（S3批量、S5分组、S6审计）
8. 管理RALPH状态（通过Python脚本读写RALPH.json）
9. 交付最终报告

**各Stage分析师职责**:
- 加载Stage专用系统提示词
- 按模板要求逐Tier/Step生成Markdown报告
- **L1: 基于模型知识生成分析假设和框架，标注`[L1-未验证]`**
- **L2: 使用SearchWeb搜索东方财富/同花顺等验证L1假设，标注`[L2-已审核]`**
- **L3: 对关键决策数据使用browser_*工具深度核实，标注`[L3-已确认]`**
- 使用sequentialthinking进行深度推理
- 输出执行证据块（含L1/L2/L3完整统计）
- 在Tier边界主动暂停，等待template_gate检查结果

### 5.2 子Agent层（Agent工具启动）

**子Agent与父Agent的交互协议**:

```python
# 伪代码：Orchestrator如何启动子Agent

def launch_sub_agent(self, agent_type: str, kit: dict) -> dict:
    """
    启动子Agent的协议：
    1. Orchestrator将kit写入临时JSON文件
    2. Orchestrator通过Agent工具启动子Agent，传递kit路径
    3. 子Agent读取kit，执行分析，写入产物文件
    4. 子Agent返回结果摘要给父Agent
    5. Orchestrator读取产物文件，继续后续Stage
    """
    kit_path = f"data/tmp/{agent_type}_kit_{datetime.now().strftime('%H%M%S')}.json"
    with open(kit_path, 'w') as f:
        json.dump(kit, f, ensure_ascii=False, indent=2)
    
    # Agent工具调用（由Kimi CLI执行）
    # 子Agent获得独立上下文，不继承父Agent对话历史
    sub_agent_result = Agent(
        description=f"启动{agent_type}子Agent",
        prompt=f"""你是{agent_type}子Agent。
请读取kit文件：{kit_path}
按系统提示词要求完成任务。
完成后将产物写入指定路径，并返回执行摘要。""",
        subagent_type="coder"  # 或自定义类型
    )
    
    return sub_agent_result
```

**子Agent的核心特性**:
- 获得**全新上下文**，不继承父Agent的对话历史
- 只能看到Orchestrator传递的**kit内容**（最小上下文）
- 产物写入文件系统，父Agent通过文件读取结果
- 子Agent可以使用与父Agent相同的工具（SearchWeb/sequentialthinking）
- 子Agent独立运行，失败不影响父Agent（除非父Agent选择阻塞等待）

### 5.3 工具脚本层（Python）

**工具脚本的设计原则**:
- 不直接调用LLM（除了extract_outputs的LLM兜底，且需明确说明）
- 作为"函数"被AI调用，返回明确的结果（PASS/FAIL、JSON产物、数据表格）
- 输入/输出通过文件系统或标准输出
- 执行时间可控（<60秒）

**AI调用工具脚本的方式**:
```
AI: 我需要检查当前Tier的质量
    ↓
AI调用Python脚本（通过Kimi CLI的代码执行能力或用户手动运行）
    ↓
Python脚本读取当前Tier文本 → 执行检查 → 返回结果
    ↓
AI根据结果决定继续或修正
```

---

## 六、执行模式：单会话 + 子Agent隔离

### 6.1 三级执行模式（v4.0重构）

```
Level 1: Stage间 ——— AI角色串行（有数据依赖，不可并行）
Level 2: Stage内 ——— AI当前对话串行 + 子Agent并行（按需）
Level 3: S6审计 ——— 子Agent隔离（上下文物理隔离）
```

#### Level 1: Stage间串行（AI角色层）

| 依赖关系 | 原因 |
|---------|------|
| S1 → S2 | S2引用S1结论 |
| S2 → S3 | S3候选池来自S2 |
| S3 → S4 | S4验算S3计算 |
| S4 → S5 | S5审核S3/S4产物 |
| S5 → S6 | S6审计S5结论 |
| S6 → S7 | S7回溯验证需S1-S6 |
| S7 → S8 | S8整合全部产物 |

#### Level 2: Stage内子Agent并行（按需）

| Stage | 并行策略 | 子Agent? | kit内容 |
|-------|---------|---------|---------|
| S1 | AI串行，无并行 | 否 | — |
| S2 | AI串行，无并行 | 否 | — |
| S3 | **每批3只标的启动子Agent** | **推荐** | 标的代码+上游摘要+该标的数据 |
| S4 | Python引擎串行验算 | 否 | — |
| S5 | **Module分两组子Agent** | **可选** | 原始数据+S5前半部分结论 |
| S6 | **必须子Agent** | **必须** | 原始事实+S5结论（无推理过程） |
| S7 | AI串行 | 否 | — |
| S8 | Python脚本整合 | 否 | — |

#### Level 3: S6子Agent隔离（必须）

**S6 Fresh Context审计的子Agent协议**:

```
Step 1: Orchestrator完成S5后
    │
Step 2: Orchestrator生成S6 kit
    │
    kit = {
        "date": "2026-05-23",
        "task": "fresh_context_audit",
        "original_data_digest": "S1-S3关键数据（纯事实，无分析）",
        "s5_conclusions": {通过标的/淘汰标的},
        "audit_dimensions": ["基本面独立性", "计算复现", "选择性执法", "颠覆性错误"],
        "system_prompt_path": ".kimi/prompts/fresh-context-auditor.md",
        "output_path": "data/products/2026-05-23/fresh_context.json"
    }
    │
Step 3: Orchestrator启动子Agent（Agent工具）
    │
Step 4: 子Agent读取kit → 加载system prompt → 执行反向审计
    │
Step 5: 子Agent将产物写入output_path → 返回摘要
    │
Step 6: Orchestrator读取产物 → 判断是否有颠覆性错误
    │
Step 7: 无颠覆性错误 → 继续S7
    有颠覆性错误 → 触发用户介入点2
```

**S6 kit设计原则（最小上下文，<3K tokens）**:
- 只包含**原始事实数据**（指数收盘、财务数据、公告摘要）
- 只包含**S5的最终结论**（通过/淘汰，目标价，风险等级）
- **刻意不包含**S1-S5的任何分析推理过程
- 子Agent的system prompt中明确禁止参考外部信息

---

## 七、上下文管理策略（v4.0简化）

### 7.1 核心认知

- LLM上下文不可逆累积（物理限制）
- Kimi CLI当前上下文窗口约256K tokens
- 不追求精确token预算管理（无法准确测量）
- 采用**启发式分段**策略：按Stage加载摘要，超长Stage分多轮生成

### 7.2 各Stage上下文加载清单

| Stage | AI加载内容 | 估算大小 | 特殊策略 |
|-------|-----------|---------|---------|
| S1 | Orchestrator指令 + S1系统提示词 + 历史修正参数 | <15K | 无 |
| S2 | S2系统提示词 + S1摘要（<500字） | <15K | 无 |
| S3 | S3系统提示词 + S1摘要 + S2摘要 + 当前批次3只标的详细数据 | <25K | 每批结束后生成批次摘要 |
| S4 | S4复核提示词 + 当前标的验算结果 | <10K | Python引擎已预计算 |
| S5 | S5系统提示词 + S1-S3摘要 + S4验算摘要 | <25K | 超长时分子Agent |
| S6 | **子Agent独立上下文**：审计员提示词 + kit（<3K） | <8K | 子Agent不继承父上下文 |
| S7 | S7系统提示词 + S1-S6摘要 | <30K | T+1日通常新对话 |
| S8 | 无AI，Python整合 | — | 从文件读取全部产物 |

**摘要生成规范**（每个Stage完成后由AI生成，Python脚本提取保存）：

```markdown
# Stage摘要: S1_MACRO

## 核心结论（<200字）
[一句话结论]

## 关键数值
- position_coefficient: 0.65
- macro_score: 62.5
- trend_strength: 0.72
- vol_strength: 中等波动

## 候选/排除列表
- 候选: []
- 排除: []

## 重要警告
- []

## 门控状态
- template_gate: PASS
- quality_gate: PASS
```

---

## 八、产物提取引擎

### 8.1 设计原则

- **规则提取为主**：从Markdown标题、表格、YAML frontmatter提取
- **LLM兜底为辅**：仅对缺失的核心字段调用LLM精简提取（明确说明不计入搜索次数）
- **宽松Schema校验**：核心字段必填，扩展字段灵活

### 8.2 结构化标记规范（轻量版）

```markdown
---
stage: S1_MACRO
date: 2026-05-23
version: v1
gate_status: PASS
---

# S1 宏观方向报告

## Tier 1 数据基座
...

## Tier 2 五维框架
...

<!-- 关键数据标记（可选增强） -->
[DATA:position_coefficient=0.65]
[DATA:macro_score=62.5]
[DATA:trend_strength=0.72]
[DATA:vol_state=中等波动]

## 执行证据块
...
```

**标记规范变更（v3.0→v4.0）**:
- XML标记 `<TIER_START>/<TIER_END>` → 改为**可选**增强，主分隔用Markdown标题
- XML `<DATA_BLOCK>` → 简化为 `[DATA:key=value]` 内联标记
- 理由：减少LLM输出负担，提升遵守率

---

## 九、质量门控体系

### 9.1 四层检查架构

| 层级 | 执行者 | 触发时机 | 失败处理 |
|------|--------|---------|---------|
| L1 template_gate | Python脚本 | 每Tier/Step输出后 | AI重做该部分 |
| L2 quality_gate | Python脚本 | Stage报告完成后 | AI重做整份报告 |
| L3 pre_delivery | Python脚本 | 全部Stage完成后 | 禁止交付 |
| L4 post_commit | git hook | git commit后 | 仅记录 |

### 9.2 template_gate设计

```python
# tools/template_gate.py

class TemplateGate:
    """模板门控 — 由AI调用的Python函数"""
    
    def check(self, tier_text: str, tier_name: str, stage: str) -> dict:
        """
        检查单个Tier/Step。
        
        Returns:
            {
                "status": "PASS|FAIL|WARN",
                "errors": ["错误描述"],
                "warnings": ["警告描述"]
            }
        """
        errors = []
        warnings = []
        
        # 检查1: 强制章节存在性（按正则匹配标题）
        # 检查2: 必要元素存在性（按关键词匹配）
        # 检查3: 禁止项（黑名单匹配）
        # 检查4: 边界标记（可选检查）
        
        return {"status": ..., "errors": errors, "warnings": warnings}
```

**AI调用方式**:
```
AI生成Tier 1后：
  "请帮我运行template_gate检查这个Tier"
  → 用户运行: python tools/template_gate.py --text "..." --tier tier1 --stage S1
  → 返回: {"status": "PASS"}
AI: "检查通过，继续Tier 2"
```

**或AI直接要求用户运行**: 
当AI需要检查产物时，AI会在回复中明确说"请运行以下命令检查"，用户复制粘贴运行后，将结果返回给AI。

---

## 十、各 Stage 详细流程

> **通用规则**:
> 1. 每 Tier/Step 完成后，AI主动暂停，调用template_gate.py检查
> 2. FAIL则AI读取错误列表，在当前对话中针对性修正
> 3. PASS则继续下一步
> 4. 全部完成后，调用extract_outputs.py提取JSON产物
> 5. 产物提取后，AI生成Stage摘要
> 6. **v4.1新增: 每处关键数据必须标注验证级别 `[L1-未验证]` / `[L2-已审核]` / `[L3-已确认]`**
> 7. **v4.1新增: 执行证据块必须包含L1/L2/L3完整统计**

### 10.1 S1 宏观方向 — AI角色：macro_analyst

**v4.1数据验证策略：L1（框架推理）→ L2（宏观数据搜索验证）**

| 步骤 | 生成内容 | 检查点 | 验证级别 | 通过标准 |
|------|---------|--------|---------|---------|
| 1 | Tier 1 数据基座 | 6维度完整 | L2（指数/CPI/M2等实时数据） | 6/6 |
| 2 | Tier 2 五维框架 | 5框架完整 | L1（周期/流动性等框架推理） | 5/5 |
| 3 | Tier 3 V5.1审计 | 假设/敏感/红队 | L1+L2 | 4/4 |
| 4 | Tier 4.1 指数方向 | 40组+TS+VS | L2（指数数据） | 全部 |
| 5 | Tier 4.2 仓位建议 | 映射表 | L1+L2 | 完整 |
| 6 | Tier 4.3 对冲工具 | 工具+公式 | L1 | 完整 |
| 7 | Q1整体门控 | q1_macro_gate.py | — | PASS |
| 8 | 执行证据块 | 完整（含L1/L2统计） | — | 有 |

### 10.2 S2 板块分析 — AI角色：sector_scout

（同v3.0，略）

### 10.3 S3 个股筛选 — AI角色：stock_picker

**v4.1变更：推荐子Agent批量分析 + 入选标的必须走L3**

| 步骤 | 生成内容 | 检查点 | 子Agent? | 验证级别 |
|------|---------|--------|---------|---------|
| 1 | Step 0 候选池 | BOM完整 | 否 | L1 |
| 2 | Step 1 故事筛选 | A/B轨 | 否 | L1 |
| 3 | Step 2 行业周期 | 4维度 | 否 | L1→L2 |
| 4-9 | Step 3-8 深度分析 | 每只标的完整分析 | **每批3只子Agent** | L1→L2 |
| 10 | Step 9 数据合规 | 完整 | 否 | L2 |
| **11** | **L3 Playwright深度核实** | **入选标的核心数据** | **否** | **L3（必走）** |
| 12 | 执行证据块 | 完整（含L1/L2/**L3**统计） | 否 | — |
| 13 | Q3整体门控 | q3_stock_gate.py | 否 | — |

**v4.1 S3 L3触发规则**：
- 最终入选的3-5只标的：PE/PB/净利润/营收/目标价计算输入必须走L3
- L3访问页面：东方财富 `quote.eastmoney.com` 或同花顺 `basic.10jqka.com.cn`
- L3提取数据与L2比对：差异<2% → [L3-已确认]；差异>5% → 以L3为准，标注L2有误

**S3子Agent批量分析协议**:
```
Orchestrator: 需要分析标的A/B/C
    │
    ├── 启动子Agent_A（分析标的A）
    ├── 启动子Agent_B（分析标的B）
    └── 启动子Agent_C（分析标的C）
    │
    子Agent独立运行 → 各写入 data/tmp/s3_batch1_{code}.md
    │
    Orchestrator读取三份子报告 → 整合为统一stock.md
```

### 10.4 S4 计算验算 — Python引擎 + AI复核

**v4.0明确：S4是纯Python脚本执行，AI仅复核**
**v4.1新增：S4计算输入数据必须经过L2验证，关键假设可触发L3**

```
Step 1: Python脚本读取S3产物中的假设参数（读取data_sources中的verify_level）
Step 2: 检查关键输入数据的验证级别：未达L2的触发L2搜索补验
Step 3: Python计算引擎独立复现利润预测和目标价
Step 4: Python生成calc_verify产物文件
Step 5: AI加载calc_verifier角色，复核假设合理性
Step 6: **v4.1: AI对关键假设（增长率/利润率等）可触发L3核实**
Step 7: AI标注差异>5%的项到RALPH.known_limitations
```

### 10.5 S5 风险审核 — AI角色：stock_reviewer

**v4.0变更：Q4 Step 11/12归属重新分配**
**v4.1数据验证策略：L1风险框架 + L2事实核查 + L3争议仲裁**

| 步骤 | 生成内容 | 归属 | 执行者 | 验证级别 |
|------|---------|------|--------|---------|
| 1 | Tier 1 硬性淘汰 | S5 | AI | L2（财务数据硬性阈值） |
| 2-9 | 模块1-8 | S5 | AI（可选子Agent分组） | L1+L2 |
| 10 | 审计门控 | S5 | AI | — |
| 11 | 审核结论 | S5 | AI | — |
| 12 | 执行证据块 | S5 | AI | 含L1/L2/**L3**统计 |
| 13 | Q4整体门控 | S5 | Python脚本 | — |
| **14** | **L3争议仲裁（按需）** | **S5** | **AI browser工具** | **L3（风险争议时触发）** |
| — | ~~Step 11 独立审计轮~~ | **S6** | **子Agent** | — |
| — | ~~Step 12 Python整合验证~~ | **S6后** | **Python脚本** | — |

**说明**: Q4模板中的"独立审计轮"和"Python整合验证"不属于S5，而是S6和后续自动化步骤。

**v4.1 S5 L3触发场景**：
- 风险事件核实：对重大风险指控（如财务造假传闻）使用browser访问公告原文
- 估值复核争议：目标价计算输入数据存在争议时走L3
- 合规性核查：对公司治理结构的最新变更进行页面核实

### 10.6 S6 Fresh Context反向审计 — 子Agent

**v4.0核心重构：从跨会话改为子Agent**
**v4.1核心变化：S6是独立的L1→L2→L3全流程重建，从零知识开始**

```
Step 1: Orchestrator完成S5
Step 2: Orchestrator生成kit文件（仅原始事实+S5结论，无推理过程）
Step 3: Orchestrator启动子Agent
Step 4: 子Agent执行反向审计（独立上下文）
    ├── L1: 子Agent基于自身知识独立重建分析
    ├── L2: 子Agent独立SearchWeb搜索验证（东方财富/同花顺）
    └── L3: 子Agent对关键结论使用browser工具深度核实（按需）
Step 5: 子Agent写入fresh_context.json
Step 6: Orchestrator读取结果，判断是否有颠覆性错误
Step 7: 无 → 继续S7；有 → 触发用户介入点2
Step 8: Python整合验证（自动化脚本，非AI）
```

**v4.1 S6的特殊性**：
- S6是**唯一一个所有数据都必须重新走L1→L2→L3的Stage**（Fresh Context原则）
- 子Agent不能看到S1-S5的任何分析推理，只能看到原始事实和S5结论
- S6的L3核实结果若与S3/S5矛盾，即为"颠覆性错误"

**子Agent提示词设计**:
```markdown
# 你是Fresh Context反向审计员

## 你的任务
对给定的标的进行独立审计，不参考任何前序分析。

## 你必须遵守的隔离规则
- 你只能看到kit中提供的原始数据和结论
- 你不能看到任何分析推理过程
- 你必须从"零知识"状态开始审计
- 如果你发现kit中的结论与原始数据矛盾，必须标注

## 审计维度
1. 基本面独立性：结论是否可由原始数据独立推导？
2. 计算复现：关键数值是否能独立复现？
3. 选择性执法：是否有遗漏的不利证据？
4. 颠覆性错误：是否有事实性错误？

## 输出格式
[DATA:fresh_context_conflicts=N]
[DATA:颠覆性_errors=[...]]
[DATA:audit_conclusion=通过/有条件通过/不通过]
```

### 10.7 S7 回测验证 — AI角色：backtest_feedback

（同v3.0，T+1日手动触发，略）

### 10.8 S8 报告整合 — Python脚本

**v4.0明确：S8是纯Python脚本，无AI角色**

```python
# tools/report_generator.py

def generate_daily_report(date_str: str) -> str:
    """
    整合全部产物生成最终报告。
    纯Python操作，不调用LLM。
    """
    # 1. 读取S1-S7全部产物
    # 2. 按模板格式整合
    # 3. 生成分层目录报告
    # 4. 写入 reports/{DATE}/daily_report.md
    pass
```

---

## 十一、RALPH状态管理

（同v3.0，略。v4.0移除`session_count`字段，改为`sub_agent_count`）

---

## 十二、断点管理

（同v3.0，略）

---

## 十三、数据获取层（v4.1 三级数据验证体系）

### 13.1 职责边界（v4.1重构）

v4.1 将数据获取从"单层搜索"升级为 **L1 AI推理 → L2 SearchWeb审核 → L3 Playwright深度核实** 的三级验证体系。

| 数据验证级别 | 执行者 | 工具 | 数据类型 | 说明 |
|-------------|--------|------|---------|------|
| **L1 AI推理** | AI角色层 | 模型内嵌知识 | 定性框架、行业认知、商业模式、周期判断 | AI基于训练数据生成分析假设，**必须标注[L1-未验证]** |
| **L2 SearchWeb审核** | AI角色层 | SearchWeb | 股价/指数/成交量、财务报表、板块数据、政策/新闻 | 搜索东方财富/同花顺等验证L1假设，**通过后标注[L2-已审核]** |
| **L3 Playwright深度核实** | AI角色层 | browser_* MCP | 关键决策数据（目标价输入、买入核心指标、争议数据） | 浏览器自动化访问页面深度核实，**通过后标注[L3-已确认]** |
| **数据存储** | Python | verify_store.py（极简） | 全部L1/L2/L3验证结果 | 按约定目录存取JSON，AI直接读写 |
| **行业知识** | AI | 知识库引用 | 投资框架、估值模型 | AI加载知识库文件 |

**核心范式转变**：
- **v4.0**: AI 搜索获取数据 → 基于数据生成分析（数据驱动）
- **v4.1**: AI 先推理生成假设（L1）→ 搜索验证假设（L2）→ 浏览器深度核实关键数据（L3）（假设验证驱动）

**三级触发规则（不是全部数据都走L3）**：

| 场景 | 使用级别 | 说明 |
|------|---------|------|
| 定性框架分析（宏观趋势、行业周期） | L1 → L2 | L2验证宏观数据是否支持L1框架 |
| 一般定量数据（PE/PB、涨跌幅） | L1 → L2 | L2获取实时数据，与L1认知比对 |
| **关键决策数据**（目标价计算输入、买入信号指标） | L1 → L2 → **L3** | 必须走完整三级 |
| **争议/异常数据**（L1与L2矛盾、数据突变） | L1 → L2 → **L3** | L3仲裁 |
| **首次覆盖标的** | L1 → L2 → **L3** | 首次必须深度核实 |
| 仅背景描述的定性信息 | L1 即可 | 不影响投资决策 |

**数据可信度升级与降级规则**：

```
升级链路:
[L1-未验证] ──L2 SearchWeb结果与L1一致或支持L1──→ [L2-已审核]
[L2-已审核] ──L3 Playwright数据与L2一致（差异<2%）──→ [L3-已确认]

降级链路:
[L1-未验证] ──L2与L1矛盾，L3确认L2正确──→ [L1-已推翻]（以L2/L3为准）
[L2-已审核] ──L3与L2矛盾（差异>5%）──→ [L2-待复核]（需重新搜索或用户介入）
```

### 13.2 数据获取新范式：L1推理为基，L2搜索审核，L3浏览器核实

**v4.1核心变更**: 在 v4.0 "AI搜索为主"的基础上，进一步升级为 **三级验证驱动** 范式。数据不再是"获取后分析"，而是"推理后验证"。

**数据流变化**:
```
v4.0模式:  AI → SearchWeb/FetchURL → 非结构化文本 → AI提取 → Python缓存/验证
v4.1模式:
  L1: AI基于知识生成分析假设 ───────────────────────────────→ 输出[L1-未验证]
  L2: AI SearchWeb（东方财富/同花顺）获取实时数据 ──→ 审核L1假设 ──→ 输出[L2-已审核]
  L3: AI browser_navigate/snapshot 访问网页深度核实 ──→ 确认关键数据 ──→ 输出[L3-已确认]
       ↓
  Python: verify_store.py 按约定目录保存全部L1/L2/L3验证结果
```

**新模式的优势**:
- **认知效率更高**: AI先基于知识快速生成分析框架（L1），再针对性验证（L2/L3），避免盲目搜索
- **验证链完整**: 每个关键结论都有明确的验证级别和依据
- **东方财富/同花顺定向审核**: L2明确指向用户指定的数据源，结果更可预期
- **L3终极可信度**: Playwright直接访问页面，绕过搜索摘要的 truncation 问题
- **幻觉可追踪**: L1假设若被L2推翻，可明确记录偏差来源

**新模式的挑战**:
- **L1幻觉风险**: AI先推理可能生成系统性偏差假设，L2/L3只能部分纠正
- **L2搜索摘要偏差**: SearchWeb返回的东方财富/同花顺数据可能被摘要截断或失真
- **L3成本与稳定性**: Playwright打开页面数秒/次，东方财富反爬可能导致失败
- **复杂度增加**: AI需判断每处分析应使用哪一级别数据
- **认知负担**: 三级标注增加了报告阅读复杂度

### 13.3 Python 数据层：极简存储（v4.1简化）

**设计原则：不复杂，直接存，直接用。**

v4.1 数据层不做复杂的类封装和逻辑判断。AI 通过 SearchWeb / browser 工具获取的数据，直接按约定目录保存为 JSON；需要时直接读取。交叉验证、数据校验由 AI 在对话中完成。

#### 13.3.1 目录约定（无需代码，直接约定）

```
data/verify/{DATE}/              # 某日全部验证数据
  l1/
    macro_framework.json         # S1 L1 宏观框架假设
    sector_logic.json            # S2 L1 板块轮动逻辑
    stock_hypothesis_{code}.json # S3 L1 个股分析假设
  l2/
    search_{keyword}.json        # SearchWeb 原始结果 + 提取数据
    cross_check.json             # 同一指标两次搜索的比对记录（AI写入）
  l3/
    page_{stock_code}_{field}.json   # Playwright 页面核实结果
    snapshot_{stock_code}.txt        # browser_snapshot 原始文本（可选）
  summary.json                   # 当日全部数据的验证级别汇总
```

#### 13.3.2 存取规范（AI 直接读写）

**保存示例**（AI 获取数据后直接写入）：

```json
// data/verify/2026-05-24/l2/search_上证指数收盘.json
{
  "timestamp": "2026-05-24T10:30:00",
  "level": "L2",
  "query": "上证指数2026年5月24日收盘 东方财富",
  "raw_result": "...SearchWeb返回的原始文本...",
  "extracted": {
    "index_name": "上证指数",
    "close": 3370.35,
    "change_pct": 0.42
  },
  "source_url": "https://...",
  "stage": "S1"
}
```

```json
// data/verify/2026-05-24/l3/page_600519_pe.json
{
  "timestamp": "2026-05-24T11:00:00",
  "level": "L3",
  "url": "https://quote.eastmoney.com/sh600519.html",
  "field": "pe_ttm",
  "l3_value": 25.8,
  "l2_value": 26.1,
  "diff_pct": 0.0115,
  "status": "一致",
  "snapshot_ref": "snapshot_600519.txt"
}
```

**读取方式**：
- AI 直接用 `ReadFile` / `Shell cat` 读取本地 JSON
- 不需要专门的 Python `get()` 方法
- 文件名带有关键词，AI 可直接定位

#### 13.3.3 交叉验证（AI 在对话中完成）

不需要 `cross_validator.py` 类。AI 在对话中：

1. 对同一指标用 2 个不同 query 搜索（如 `"贵州茅台PE 东方财富"` vs `"600519市盈率 同花顺"`）
2. 将两次结果分别保存到 `l2/search_*.json`
3. AI 直接比对两个 JSON 中的 `extracted` 数值
4. 差异 < 5% → 记录到 `l2/cross_check.json` → 标注 `[L2-已审核]`
5. 差异 > 5% → 触发 L3 或用户介入

```json
// data/verify/2026-05-24/l2/cross_check.json
{
  "checks": [
    {
      "field": "上证指数收盘",
      "query1": "上证指数收盘 东方财富",
      "query2": "沪指今日收盘 同花顺",
      "value1": 3370.35,
      "value2": 3370.40,
      "diff_pct": 0.00015,
      "status": "PASS"
    }
  ]
}
```

#### 13.3.4 数据校验（AI 在对话中完成）

不需要 `data_validator.py` 类。AI 在对话中直接判断：

| 检查项 | AI 判断方式 | 示例 |
|--------|-----------|------|
| L1 数值合理性 | AI 常识判断 | PE=-5？明显错误，触发 L2 |
| L2 提取完整性 | AI 检查字段是否为 null | 净利润为 null？重新搜索 |
| L3 与 L2 一致性 | AI 直接比对两个 JSON | L3=25.8, L2=26.1 → 差异 1.15% → 通过 |
| 数据突变 | AI 与昨日数据比对 | PE 从 25 突变为 8？触发 L3 核实 |

#### 13.3.5 为什么可以这么简？

| 复杂方案（原 v4.1 草案） | 简化方案（当前） | 理由 |
|------------------------|----------------|------|
| `SearchCache` 类（TTL/哈希/分层目录） | 直接按日期+级别存 JSON | AI 不需要 TTL，同一天数据直接复用即可 |
| `PlaywrightCache` 类（URL 哈希/TTL） | 直接按 `{code}_{field}.json` 存 | 文件名即关键词，AI 直接定位 |
| `DataExtractor` 类（正则模式库） | AI 直接从文本提取 | LLM 理解上下文比正则更准确 |
| `CrossValidator` 类（dataclass/报告生成） | AI 比对两个 JSON 后手写结论 | 差异判断需要上下文，AI 比规则更灵活 |
| `SearchLogger` 类（计数/统计方法） | 直接用 JSON 数组追加 | 不需要专门的方法，文件即日志 |
| `DataValidator` 类（范围字典） | AI 常识判断 | PE 合理范围因行业而异，AI 更懂上下文 |

**核心认知**：这些 Python 类的功能（提取、校验、比对）AI 在对话中都能做，而且做得更灵活。Python 层只需要**提供一个约定好的文件系统结构**，让 AI 知道"数据存在哪里、怎么命名"，就足够了。


### 13.4 AI数据验证策略指南

> **本节供AI角色层参考**：各Stage分析师如何高效使用L1/L2/L3三级验证体系。

#### 13.4.1 各Stage数据验证策略

| Stage | L1用途 | L2用途 | L3触发条件 | 说明 |
|-------|--------|--------|-----------|------|
| S1 | 宏观框架、周期判断 | 验证最新宏观数据（CPI/M2/PMI/指数收盘） | 宏观数据异常/矛盾时 | L1生成框架→L2填充数据 |
| S2 | 板块轮动逻辑 | 验证板块涨幅、资金流向 | 重点板块数据争议 | L1推理轮动→L2验证 |
| S3 | 商业模式/竞争力分析 | 验证PE/PB/净利润/营收 | **入选标的必走L3** | L1分析→L2数据→L3深度核实 |
| S4 | 计算假设合理性 | 验证计算输入数据 | 关键假设争议 | L2验证输入→L3核实核心假设 |
| S5 | 风险框架推理 | 验证风险事件、公告 | 重大风险争议 | L1风险框架→L2事实核查 |
| S6 | 独立重建分析（Fresh Context） | 独立搜索验证 | 颠覆性错误核查 | S6是独立的L1→L2→L3全流程 |

#### 13.4.2 L2 SearchWeb 搜索规范（东方财富/同花顺定向）

**搜索query设计规范**：

| 数据类型 | 推荐Query模板 | 示例 |
|---------|-------------|------|
| 指数收盘 | `{指数名称}{日期}收盘点位 东方财富` | "上证指数2026年5月24日收盘 东方财富" |
| 个股股价 | `{股票名称/代码}{日期}收盘价 同花顺` | "贵州茅台600519今日收盘价 同花顺" |
| 财务数据 | `{公司名}{年度/季度}净利润/营收 东方财富` | "贵州茅台2025年年报净利润 东方财富" |
| 宏观数据 | `{指标名称}{日期}` | "中国4月CPI同比" |
| 板块数据 | `{板块名}{日期}涨跌幅 东方财富` | "申万半导体行业2026年5月24日涨幅 东方财富" |
| 资金流向 | `{日期}北向资金流向 同花顺` | "5月24日北向资金净流入 同花顺" |
| 政策信息 | `{关键词}最新政策` | "证监会最新减持新规" |
| 公司公告 | `{公司名}最新公告 东方财富` | "宁德时代最新公告 东方财富" |

**定向搜索原则**：
- 优先在query中显式包含"东方财富"或"同花顺"，引导搜索结果指向目标网站
- 搜索结果中必须识别并记录数据来源URL
- 若搜索结果未明确来自东方财富/同花顺，需补充搜索

#### 13.4.3 L1/L2/L3 数据可信度分级（v4.1定义）

| 级别 | 定义 | 执行方式 | 可信度 | 标注规范 |
|------|------|---------|--------|---------|
| **L1** | AI推理 | 模型基于训练数据生成假设/框架 | 基础，需验证 | `[L1-未验证]` |
| **L2** | SearchWeb审核 | AI搜索东方财富/同花顺等验证L1，AI在对话中比对两次搜索结果 | 较高 | `[L2-已审核]` |
| **L3** | Playwright深度核实 | AI通过browser_*工具访问页面深度核实关键数据 | 最高 | `[L3-已确认]` |

**验证升级规则**：
- 所有**关键数据**（用于计算目标价、仓位系数、买入信号的数值）必须达到**L2**
- 涉及**最终买入/卖出决策**的核心数据必须达到**L3**
- 仅用于背景描述的**定性信息**可接受L1
- **L3触发条件**（满足任一即触发）：(1)最终入选标的的核心数据；(2)L1与L2矛盾；(3)数据异常突变；(4)首次覆盖标的

#### 13.4.4 各Stage搜索/核实次数预算

| Stage | L2搜索次数 | L3核实次数 | 说明 |
|-------|-----------|-----------|------|
| S1 | 12-20次 | 0-2次 | 宏观数据一般不需L3 |
| S2 | 10-15次 | 0-2次 | 重点板块可选L3 |
| S3 | 15-25次/只 | **3-5次/入选标的** | 入选标的必走L3 |
| S5 | 8-12次/只 | 1-2次/争议项 | 风险争议时触发L3 |
| S6 | 5-10次 | 2-3次 | 颠覆性错误核查 |

**单次流水线总计**: 约80-120次SearchWeb调用 + 10-20次Playwright深度核实

**优化策略**：
1. 批量搜索：一个query获取多个相关指标
2. 缓存优先：每次搜索/浏览前检查对应cache
3. 避免重复：同一指标同一天不重复搜索或浏览
4. L3按需触发：非关键数据不走L3，控制成本

### 13.5 数据质量保障机制（v4.1 三级验证流程）

#### 13.5.1 L1→L2→L3 完整验证流程

```
AI生成分析假设（L1推理）
    │
    ├── 输出标注 [L1-未验证]
    │
    ▼
L2 SearchWeb 审核
    │
    ├── Step 1: 检查search_cache
    │   ├── 缓存命中 → 返回缓存数据
    │   └── 缓存未命中 → 继续
    │
    ├── Step 2: AI执行SearchWeb（定向东方财富/同花顺）
    │   ├── 获取原始文本
    │   ├── Python保存到search_cache（raw）
    │   └── search_logger记录日志（标注L2）
    │
    ├── Step 3: AI从文本中提取结构化数据
    │   ├── Python data_extractor辅助提取
    │   └── 保存到search_cache（extracted）
    │
    ├── Step 4: L2层内交叉验证
    │   ├── AI用不同query执行第2次搜索
    │   ├── Python cross_validator比对两次结果
    │   ├── 差异<5% → [L2-已审核]
    │   ├── 差异5-10% → [L2-已审核-有警告]
    │   └── 差异>10% → [L2-待复核]，可能触发L3
    │
    ├── Step 5: L1与L2一致性检查
    │   ├── L1与L2一致 → 升级标注为 [L2-已审核]
    │   ├── L1与L2矛盾 → L1标注 [L1-待验证]，以L2为准
    │   └── 矛盾重大 → 触发L3仲裁
    │
    ▼
L3 Playwright 深度核实（按需触发）
    │
    ├── Step 6: 检查本地L3缓存
    │   ├── 检查 `data/verify/{DATE}/l3/page_{code}_{field}.json` 是否存在
    │   ├── 存在且为今日 → 直接读取，跳过L3
    │   └── 不存在或过期 → 继续
    │
    ├── Step 7: AI执行browser_navigate访问目标页面
    │   ├── 东方财富个股页: https://quote.eastmoney.com/{code}.html
    │   ├── 同花顺个股页: https://basic.10jqka.com.cn/{code}.html
    │   └── 其他官方页面（交易所、公司官网等）
    │
    ├── Step 8: AI执行browser_snapshot获取页面内容
    │   ├── AI从snapshot中提取关键数据
    │   └── Python按约定保存到 `data/verify/{DATE}/l3/page_{code}_{field}.json`
    │
    ├── Step 9: Python data_validator校验L3一致性
    │   ├── L3与L2差异<2% → [L3-已确认]
    │   ├── L3与L2差异2-5% → [L3-已确认-有差异]，标注差异
    │   └── L3与L2差异>5% → [L3-已确认-L2有误]，以L3为准，触发L2复核
    │
    └── Step 10: 数据进入报告，标注最终验证级别
```

#### 13.5.2 数据异常处理（v4.1全层级）

| 异常场景 | 检测层级 | 检测方式 | 处理策略 |
|---------|---------|---------|---------|
| L1数值明显不合理（PE为负/股价0元） | L1 | data_validator范围检查 | 标记[L1-异常]，强制触发L2验证 |
| L1推理与常识矛盾 | L1 | template_gate检查 | 要求AI自检L1假设并说明依据 |
| 搜索结果为空 | L2 | AI判断 | 换query重试2次，仍空则标注[L2-数据缺失] |
| L2提取数值为None | L2 | data_extractor返回空 | 手动搜索或标注[L2-待确认] |
| L2交叉验证差异>10% | L2 | cross_validator标记FAIL | 触发L3或用户介入 |
| L1与L2矛盾 | L1/L2 | AI比对 | L1降级为[L1-待验证]，以L2为准；重大矛盾触发L3 |
| Playwright页面加载失败 | L3 | browser_navigate超时 | 重试1次，仍失败则降级为[L2-已审核] |
| Playwright页面结构变化 | L3 | AI无法提取数据 | 标记[L3-页面异常]，降级为[L2-已审核]，记录待修复 |
| L3与L2差异>5% | L2/L3 | data_validator校验 | 以L3为准[L3-已确认]，L2标注[L2-有误待复核] |
| 搜索结果与常识矛盾 | L2 | template_gate检查 | 要求AI重新搜索并解释 |

#### 13.5.3 数据持久化规范（v4.1全层级归档）

每次分析完成后，所有三级验证结果应归档：

```
data/verify_archive/{DATE}/
  l1_hypotheses.jsonl       # L1推理假设记录（含标注[L1-未验证/已推翻]）
  l2_search/
    search_log.jsonl        # L2搜索审计日志
    raw/
      {hash1}.json          # 原始搜索结果
    extracted/
      {hash1}.json          # 提取后的结构化数据
    validated/
      cross_validation_report.json  # 交叉验证报告
  l3_playwright/
    playwright_log.jsonl    # L3浏览审计日志
    snapshots/
      {hash1}.txt           # 页面 Accessibility Tree 快照
    screenshots/
      {hash1}.png           # 页面截图
    extracted/
      {hash1}.json          # 从页面提取的结构化数据
  final_data_sources.json   # 全部关键数据的最终验证级别汇总
```

**用途**：
- 日后审计时可追溯数据来源（从L1假设到L3页面快照）
- 回测时可核查原始数据和验证链路
- 争议时可复查搜索过程和页面截图
- L1幻觉分析：统计哪些类型的L1假设最容易被L2推翻

### 13.6 L3 Playwright 深度核实规范（v4.1新增）

#### 13.6.1 适用场景与触发条件

**必须走L3的场景**（满足任一）：
1. **最终入选标的的核心数据**：S3最终推荐的3-5只个股的PE/PB/净利润/目标价计算输入
2. **L1与L2存在矛盾**：AI推理结果与SearchWeb搜索数据不一致
3. **数据异常突变**：某指标较前一日变化>20%（如PE从25突变为8）
4. **首次覆盖标的**：此前未分析过的股票，首次进入候选池
5. **涉及买入/卖出决策的数据**：目标价、止损位、仓位系数等

**可选走L3的场景**：
- 重点板块的龙头股市值/营收数据
- 争议性公告的原文核实
- 用户特别要求深度核实的数据

#### 13.6.2 东方财富/同花顺页面访问规范

**推荐访问页面**：

| 数据类型 | 东方财富URL模板 | 同花顺URL模板 |
|---------|----------------|--------------|
| 个股行情 | `https://quote.eastmoney.com/{code}.html` | `https://basic.10jqka.com.cn/{code}.html` |
| 个股财务 | `https://f10.eastmoney.com/FinanceAnalysis/{code}.html` | `https://basic.10jqka.com.cn/{code}/finance.html` |
| 公司公告 | `https://data.eastmoney.com/notices/detail/{code}.html` | — |

**访问流程**：
```
Step 1: browser_navigate 访问目标URL
Step 2: browser_wait_for 等待页面加载（2-3秒）
Step 3: browser_snapshot 获取页面 Accessibility Tree
Step 4: AI从snapshot中提取目标数据
Step 5: 如需截图留存: browser_take_screenshot
```

**注意事项**：
- 东方财富页面可能有反爬，频繁访问可能要求验证码
- 若页面加载失败，重试1次；仍失败则降级为L2
- 页面结构可能变化，需记录snapshot用于日后排查
- 单次browser_navigate + browser_snapshot约3-5秒

#### 13.6.3 L3 成本与性能控制

| 指标 | 预算 | 说明 |
|------|------|------|
| 单次流水线L3次数 | 10-20次 | 非入选标的不走L3 |
| 单次L3耗时 | 3-5秒 | browser_navigate + snapshot |
| L3总耗时预算 | <2分钟 | 占流水线总时间的可控比例 |
| 页面截图存储 | 保留7天 | 过期自动清理 |
| snapshot文本存储 | 保留30天 | 用于审计追溯 |

**成本控制策略**：
1. **严格触发条件**：只有满足13.6.1条件才走L3
2. **缓存优先**：每次L3前检查 `data/verify/{DATE}/l3/` 下是否已有该标的的核实记录
3. **批量核实**：同一标的的多个指标在一次页面访问中全部提取
4. **失败降级**：L3失败不阻塞流水线，降级为[L2-已审核]

#### 13.6.4 L3 与 MCP browser 工具的关系

v4.1中L3层直接使用Kimi CLI的MCP browser工具：

| MCP工具 | L3用途 | 使用频率 |
|--------|--------|---------|
| `browser_navigate` | 打开目标页面 | 每次L3必用 |
| `browser_snapshot` | 获取页面文本内容 | 每次L3必用 |
| `browser_click` | 点击"展开"/"更多"等按钮 | 偶尔（需查看隐藏内容） |
| `browser_take_screenshot` | 留存页面截图证据 | 推荐（关键数据） |
| `browser_evaluate` | 执行JS提取特定元素 | 偶尔（页面结构复杂时） |

**备选方案**：
- 若MCP browser工具不可用，可使用Python Playwright脚本作为备选
- 但当前环境已验证MCP browser工具可用（.playwright-mcp/目录有东方财富访问记录）

### 13.7 对产物Schema的影响（v4.1更新）

由于数据获取方式升级为三级验证，产物Schema需增加完整验证链路字段：

```python
# agent_runtime/schemas/base.py

from pydantic import BaseModel, Field
from typing import List, Optional

class DataSource(BaseModel):
    """数据来源记录（v4.1三级验证）"""
    field: str                      # 字段名（如"收盘价"）
    l1_hypothesis: str = ""         # L1 AI推理值/假设
    l2_query: str = ""              # L2搜索query
    l2_source_urls: List[str] = []  # L2来源URL（东方财富/同花顺等）
    l2_value: float = 0.0           # L2提取值
    l3_url: str = ""                # L3访问页面URL
    l3_snapshot_file: str = ""      # L3页面快照路径
    l3_value: float = 0.0           # L3提取值
    verify_level: str = "L1"        # L1-未验证 / L2-已审核 / L3-已确认 / L1-已推翻
    cross_validated: bool = False   # L2是否经过交叉验证
    l3_trigger_reason: str = ""     # 触发L3的原因
    raw_excerpt: str = ""           # 原始文本摘录（<200字）
    cached_at: str = ""             # 缓存时间

class DataProduct(BaseModel):
    """带数据溯源的产物基类"""
    meta: dict = Field(default_factory=dict)
    data_sources: List[DataSource] = Field(
        default_factory=list,
        description="所有关键数据的完整L1/L2/L3验证记录"
    )
    verify_summary: dict = Field(
        default_factory=dict,
        description="验证摘要：{l1_count, l2_count, l3_count, l1_overturned_count}"
    )
```

**每个Stage产物必须包含的关键数据溯源**：
- S1: 指数收盘、CPI、M2、PMI、美债收益率的L1→L2验证记录
- S2: 板块涨跌幅、资金流向的L1→L2验证记录
- S3: 个股PE/PB/净利润/营收的**L1→L2→L3完整链路**（入选标的）
- S5: 目标价复核、公告核查的L1→L2验证记录（争议项含L3）

**执行证据块新增要求（v4.1）**：
```markdown
执行证据：
- L1 AI推理假设数：[N]个
- L2 SearchWeb审核次数：[N]次（东方财富/同花顺等）
- L2交叉验证次数：[N]次（关键数据）
- L3 Playwright深度核实次数：[N]次
- L1假设被L2推翻数：[N]个
- L2被L3纠正数：[N]个
- 数据异常标注：[N]处
- 未走L3的原因说明：[如"非关键数据"/"缓存命中"等]
```

---

## 十四、安全规范与测试策略

（同v3.0，略）

---

## 十五、实现路线图

### Phase 1: 工具脚本基础设施（第1-2周）

| 任务 | 产物 | 优先级 |
|------|------|--------|
| 创建目录结构 | mkdir | P0 |
| 实现RALPH状态管理 | `agent_runtime/ralph/` | P0 |
| 实现断点管理 | `agent_runtime/checkpoint.py` | P0 |
| 定义产物Schema（含L1/L2/L3验证链路） | `agent_runtime/schemas/*.py` | P0 |
| 实现数据获取层 | `agent_runtime/data_layer/` | P0 |
| 实现template_gate | `tools/template_gate.py` | P0 |
| 实现extract_outputs | `tools/extract_outputs.py` | P0 |
| 编写prompt模板 | `.kimi/prompts/*.md` | P0 |
| 编写子Agent kit模板 | `.kimi/prompts/sub-agent/*.md` | P0 |
| **v4.1新增：实现verify_store.py** | `agent_runtime/data_layer/verify_store.py` | **P0** |
| **v4.1新增：约定verify目录结构** | `data/verify/{DATE}/l1/l2/l3/` | **P0** |

### Phase 2: AI角色层验证（第3-4周）

| 任务 | 产物 |
|------|------|
| 验证Orchestrator提示词 | 完整流水线空转（mock数据） |
| 验证S1角色提示词 | 生成完整Q1报告（含L1→L2验证标注） |
| 验证S2角色提示词 | 生成完整Q2报告（含L1→L2验证标注） |
| 验证S3角色提示词 | 生成完整Q3报告（**含L1→L2→L3完整链路**） |
| 验证子Agent协议 | S3批量、S6审计测试 |
| **v4.1新增：验证L3 Playwright子程序** | **东方财富/同花顺页面访问测试** |
| **v4.1新增：验证三级验证状态机** | **L1→L2→L3升级/降级测试** |
| 集成测试 | 端到端S1→S3 |

### Phase 3: 全流程验证（第5-6周）

| 任务 | 产物 |
|------|------|
| 验证S3-S5 | 个股+审核完整报告（含L3深度核实） |
| 验证S6子Agent | Fresh Context审计（独立L1→L2→L3） |
| 验证S4计算引擎 | 外部复现（L2验证输入+L3核实假设） |
| 验证S7-S8 | 回测+报告整合 |
| **v4.1新增：L1幻觉分析** | **统计L1被L2推翻的类型和频率** |
| **v4.1新增：L3成本分析** | **单流水线L3次数/耗时/成功率统计** |
| 全流程端到端测试 | 完整分析某日行情（含三级验证全链路） |

### Phase 4: 优化与文档（第7-8周）

| 任务 | 产物 |
|------|------|
| 性能优化 | 上下文管理、批次策略、L3缓存命中率优化 |
| 错误处理 | 降级方案、异常恢复、L3失败降级机制 |
| **v4.1新增：LangGraph混合架构预研** | **L3子程序LangGraph化可行性报告** |
| 操作手册 | README.md（含三级验证使用指南） |
| 验收测试 | pytest全部通过 |

---

## 十六、附录

### A. 核心文件清单

（同v3.0，略）

### B. 关键变更对照表

#### B.1 v3.0 → v4.0 变更

| 变更项 | v3.0 | v4.0 | 原因 |
|--------|------|------|------|
| S6执行 | 强制跨会话 | **子Agent模式** | 用户反馈 |
| Orchestrator | Python类 | **AI角色** | 场景对齐 |
| LLMClient | Python封装 | **移除** | 技术不可行 |
| Service层 | Python类 | **AI角色+提示词** | 场景对齐 |
| S5 vs Q4 | S5含15步 | **S5=10步, S6=Step11** | 逻辑一致 |
| 边界标记 | 强制XML | **Markdown为主, XML可选** | LLM友好 |
| 产物Schema | 严格嵌套 | **宽松核心字段** | 提取鲁棒 |
| SearchWeb | AI直接使用 | **AI直接使用+Python缓存** | 移除API封装，强化缓存验证 |
| ContextManager | Python估算token | **启发式分段** | 实用 |
| LangChain | 未提及 | **附录评估+预留** | 用户询问 |

#### B.2 v4.0 → v4.1 变更

| 变更项 | v4.0 | v4.1 | 原因 |
|--------|------|------|------|
| 数据验证体系 | 单层搜索+交叉验证 | **L1推理→L2审核→L3核实** | 用户要求 |
| L1定义 | 单次SearchWeb | **AI模型知识推理** | 假设验证驱动范式 |
| L2定义 | 多源交叉验证 | **SearchWeb审核（东方财富/同花顺定向）** | 用户指定数据源 |
| L3定义 | FetchURL官方源 | **Playwright深度核实（browser MCP）** | 用户要求深度核实 |
| 数据存储 | search_cache等4个类 | **极简verify_store（1个模块）** | 去除冗余类封装 |
| 产物Schema | 单层数据来源 | **完整L1/L2/L3验证链路** | 可追溯 |
| 执行证据 | 搜索次数 | **L1假设数/L2审核数/L3核实数/推翻数** | 完整验证记录 |
| LangChain评估 | "当前不推荐" | **"当前不推荐，但中期建议混合架构"** | L3工具链复杂度增加 |
| 数据归档 | search_archive | **verify_archive（l1/l2/l3分层）** | 全层级审计 |

### C. LangChain / LangGraph 深度评估报告（v4.1更新）

#### C.1 评估结论：当前不推荐，但中期建议引入混合架构

v4.1的三级数据验证体系（L1/L2/L3）涉及更多工具编排和状态转换，LangGraph的吸引力相比v4.0有显著提升。

| 维度 | v4.0评估 | v4.1再评估 | 说明 |
|------|---------|-----------|------|
| 运行环境 | ❌ 不适配 | ❌ 不适配 | Kimi CLI交互模式仍无法直接运行LangGraph |
| LLM抽象 | ❌ 不适配 | ❌ 不适配 | LangChain封装标准API，Kimi CLI非标准API |
| 工作流编排 | ✅ 高度契合 | ✅ **更契合** | L1→L2→L3状态机可用StateGraph精确建模 |
| 工具链管理 | ⚠️ 一般 | ✅ **高度契合** | L2 SearchWeb + L3 browser可用ToolNode统一管理 |
| 状态管理 | ✅ 有用 | ✅ **更有用** | 三级验证状态（未验证→已审核→已确认）与持久化状态图天然匹配 |
| 子图 | ✅ 有用 | ✅ **更有用** | L1/L2/L3可建模为独立子图，复用于各Stage |
| 人机交互节点 | ⚠️ 未评估 | ✅ **契合** | S6审计后"用户介入点"可用interrupt实现 |
| 学习成本 | ⚠️ 中等 | ⚠️ 中等 | 未变，但收益提升使成本收益比改善 |
| 依赖风险 | ⚠️ 存在 | ⚠️ 存在 | LangGraph版本迭代快，breaking changes风险 |

#### C.2 不立即全面引入的核心原因（未变）

1. **运行环境根本不匹配**: 当前是Kimi CLI交互模式，LangGraph需要独立Python进程。这是不可逾越的障碍。

2. **当前模式的价值**: 人机交互驱动允许人类在每个Stage介入、修正，这是全自动LangGraph难以替代的。

#### C.3 v4.1新增：混合架构建议

虽然全面迁移不现实，但建议**中期引入混合架构**：

```
当前架构（v4.1）:
┌─────────────────────────────────────────┐
│  Kimi CLI 交互层（AI角色层）            │
│  Orchestrator 调度 S1→S8                │
└─────────────────────────────────────────┘
                   │
    ┌──────────────┼──────────────┐
    ▼              ▼              ▼
  tools/    data_layer/    .kimi/prompts/
```

建议的混合架构（v4.x中期）:
```
┌─────────────────────────────────────────┐
│  Kimi CLI 交互层（AI角色层）            │
│  Orchestrator 调度 S1→S8                │
│  **关键变化：L3 Playwright子图由LangGraph驱动** │
└─────────────────────────────────────────┘
                   │
    ┌──────────────┼──────────────────────┐
    ▼              ▼                      ▼
  tools/    data_layer/          LangGraph子程序
  (不变)     (search_cache不变)   (playwright_l3_subgraph)
                                   - 自动执行browser_navigate
                                   - 自动提取关键数据
                                   - 自动与L2比对
                                   - 返回[L3-已确认]或异常
```

**混合架构的具体建议**：

| 组件 | 当前实现 | 建议中期引入 | 理由 |
|------|---------|-------------|------|
| S1-S8 主流水线 | AI交互驱动 | **保持不变** | 人机交互价值不可替换 |
| L3 Playwright核实 | AI手动调用browser工具 | **LangGraph子程序** | 确定性高、步骤固定、适合自动化 |
| S4 计算引擎 | Python脚本 | **保持不变** | 已足够 |
| 数据验证状态机 | Python字典 | **LangGraph子图** | 状态转换复杂，LangGraph更可靠 |
| 产物提取 | extract_outputs.py | **保持不变** | 规则提取为主，不需要 |

**LangGraph子程序示例（L3 Playwright自动化）**：

```python
# agent_runtime/langgraph_l3/l3_subgraph.py
# 中期引入的LangGraph子程序（非当前必需）

from langgraph.graph import StateGraph, END
from typing import TypedDict

class L3VerifyState(TypedDict):
    stock_code: str
    target_fields: list      # ["pe", "pb", "price"]
    l2_values: dict          # L2提取的值
    l3_values: dict          # L3从页面提取的值
    verify_status: str       # PASS / WARN / FAIL
    screenshot_paths: list

# 节点1: 打开东方财富页面
async def open_eastmoney(state: L3VerifyState):
    # Playwright自动化打开页面
    ...

# 节点2: 提取数据
async def extract_data(state: L3VerifyState):
    # 从snapshot提取PE/PB/price
    ...

# 节点3: 与L2比对
async def compare_l2(state: L3VerifyState):
    # 自动比对差异
    ...

# 构建子图
l3_graph = StateGraph(L3VerifyState)
l3_graph.add_node("open", open_eastmoney)
l3_graph.add_node("extract", extract_data)
l3_graph.add_node("compare", compare_l2)
l3_graph.add_edge("open", "extract")
l3_graph.add_edge("extract", "compare")
l3_graph.add_edge("compare", END)

# AI调用方式：
# result = await l3_graph.ainvoke({"stock_code": "600519", ...})
```

#### C.4 更新的迁移时机建议

- **立即（v4.1）**: 不引入LangGraph，继续使用当前AI交互驱动模式
- **中期（v4.2-4.3）**: 引入LangGraph子程序处理L3 Playwright自动化，主流水线保持AI交互
- **长期（v5.0+）**: 若系统演进为全自动程序驱动，全面迁移到LangGraph

#### C.5 预留迁移路径（v4.1更新）

```python
# 预留的LangGraph状态定义（与当前RALPH兼容，新增verify层级）

from typing import TypedDict

class StockAIState(TypedDict):
    date: str
    current_stage: str       # "S1" / "S2" / ...
    products: dict           # {stage: product_json}
    digests: dict            # {stage: digest_text}
    ralph_state: dict        # 与当前RALPH.json格式一致
    gate_results: list
    user_interventions: list
    verify_state: dict       # v4.1新增：{l1_hypotheses, l2_results, l3_results}
```

### D. 已知限制（v4.1更新）

| 编号 | 限制 | 缓解措施 |
|------|------|---------|
| L1 | LLM上下文不可逆 | 启发式分段、子Agent隔离 |
| L2 | template_gate依赖自我声明 | 过程检查+产物交叉验证 |
| L3 | 子Agent产物质量不可控 | kit严格最小化、明确输出格式 |
| L4 | Windows无法后台运行 | 提醒+手动触发 |
| L5 | Token估算不精确 | 保守安全余量 |
| L6 | 计算引擎GIGO | LLM复核假设、标注偏差 |
| L7 | 子Agent失败不通知父Agent | Orchestrator轮询检查产物文件 |
| **L8** | **L1 AI推理幻觉风险** | **强制L2验证关键数据；记录L1被推翻案例；定期分析幻觉模式** |
| **L9** | **L3 Playwright稳定性** | **东方财富反爬→失败降级为L2；页面结构变化→记录待修复；重试机制** |
| **L10** | **L3时间成本** | **严格触发条件；缓存优先；批量提取；单次流水线L3预算<2分钟** |
| **L11** | **三级标注增加认知负担** | **报告模板中标注位置标准化；执行证据块统一格式；提供图例说明** |

---

> **架构方案 v4.1 完成。**
> **本方案在v4.0基础上，经深度多Agent反向审核，完成数据验证体系的三级重构。**
> **核心改进：L1 AI推理 → L2 SearchWeb审核（东方财富/同花顺） → L3 Playwright深度核实。**
> **LangChain/LangGraph评估结论更新：当前不推荐全面引入，但中期建议采用混合架构（LangGraph子程序处理L3自动化）。**
> **可作为AI逐步生成实现的权威蓝图。**
