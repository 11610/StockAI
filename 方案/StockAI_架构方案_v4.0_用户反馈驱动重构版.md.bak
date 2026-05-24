# StockAI 多Agent自动编排架构方案 v4.0（用户反馈驱动重构版）

> **状态**: 生产就绪版，可直接用于AI逐步生成实现
> **日期**: 2026-05-23
> **前序版本**: v3.0（经二次深度审核，修复15项问题 + 响应用户3项核心反馈）
> **核心原则**: AI角色层与工具脚本层分离 + 子Agent隔离关键任务 + 文件系统持久化 + 单会话内完成
> **执行模式**: AI在当前对话中扮演Orchestrator逐Stage调度；工具脚本辅助检查与提取；子Agent处理需隔离的任务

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
7. **数据获取层重构（核心变更）**: 移除akshare/tushare，数据获取完全由AI通过SearchWeb/FetchURL完成；Python层改为搜索缓存、数据提取辅助、交叉验证
8. **Service基类修正保持角色**: 修正时不切换system prompt，保持原角色上下文
9. **Stage内子Agent并行明确化**: 明确S3批量、S5分组、S6审计使用子Agent
10. **新增LangChain/LangGraph评估附录**: 明确当前不推荐，预留迁移路径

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
| **AI角色层** | Kimi（当前对话中的AI） | 角色扮演、报告生成、决策判断、工具调用、子Agent调度 | Orchestrator、S1-S8各角色 |
| **子Agent层** | Kimi Agent工具启动的独立实例 | 上下文隔离任务、批量并行处理 | S3批量分析Agent、S5分组Agent、S6 Fresh Context Agent |
| **工具脚本层** | 本地Python脚本 | 数据获取、产物提取、门控检查、状态管理、断点保存 | template_gate.py、extract_outputs.py、data_layer、ralph |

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
│  data_layer: 搜索缓存 + 数据提取 + 交叉验证                                   │
│  ralph/: 状态管理 + 渲染                                                      │
│  checkpoint/: 断点保存/恢复                                                   │
└─────────────────────────────────────────────────────────────────────────────┘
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
│   │   ├── search_cache.py            # 搜索缓存（原始结果+提取数据）
│   │   ├── data_extractor.py          # 数据提取辅助（非结构化→结构化）
│   │   ├── cross_validator.py         # 交叉验证（多源比对一致性）
│   │   ├── search_logger.py           # 搜索日志（审计追踪）
│   │   └── data_validator.py          # 数据完整性校验（范围/格式/逻辑）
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
    ├── test_search_cache.py
    ├── test_cross_validator.py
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
| 数据获取 | **AI SearchWeb** | 内置 | **主数据源：市场数据/财务数据/政策新闻** |
| 数据获取 | **AI FetchURL** | 内置 | **深度查询：公告/研报/网页** |
| Markdown解析 | mistletoe | 最新 | AST解析（extract_outputs用） |
| 日志 | loguru | 最新 | 结构化日志 |
| 测试 | pytest | 7.x+ | 单元测试与集成测试 |
| **AI环境** | **Kimi CLI** | 最新 | 对话执行环境 |
| **AI工具** | **SearchWeb / FetchURL / sequentialthinking / Agent** | 内置 | 联网搜索、深度思考、子Agent |
| 版本控制 | git | 2.x+ | 产物与代码版本控制 |

**注意**: v4.0明确**不引入**LangChain/LangGraph（详见附录E）。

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
- 使用SearchWeb获取实时数据
- 使用sequentialthinking进行深度推理
- 输出执行证据块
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

### 10.1 S1 宏观方向 — AI角色：macro_analyst

| 步骤 | 生成内容 | 检查点 | 通过标准 |
|------|---------|--------|---------|
| 1 | Tier 1 数据基座 | 6维度完整 | 6/6 |
| 2 | Tier 2 五维框架 | 5框架完整 | 5/5 |
| 3 | Tier 3 V5.1审计 | 假设/敏感/红队 | 4/4 |
| 4 | Tier 4.1 指数方向 | 40组+TS+VS | 全部 |
| 5 | Tier 4.2 仓位建议 | 映射表 | 完整 |
| 6 | Tier 4.3 对冲工具 | 工具+公式 | 完整 |
| 7 | Q1整体门控 | q1_macro_gate.py | PASS |
| 8 | 执行证据块 | 完整 | 有 |

### 10.2 S2 板块分析 — AI角色：sector_scout

（同v3.0，略）

### 10.3 S3 个股筛选 — AI角色：stock_picker

**v4.0变更：推荐子Agent批量分析**

| 步骤 | 生成内容 | 检查点 | 子Agent? |
|------|---------|--------|---------|
| 1 | Step 0 候选池 | BOM完整 | 否 |
| 2 | Step 1 故事筛选 | A/B轨 | 否 |
| 3 | Step 2 行业周期 | 4维度 | 否 |
| 4-9 | Step 3-8 深度分析 | 每只标的完整分析 | **每批3只子Agent** |
| 10 | Step 9 数据合规 | 完整 | 否 |
| 11 | 执行证据块 | 完整 | 否 |
| 12 | Q3整体门控 | q3_stock_gate.py | 否 |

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

```
Step 1: Python脚本读取S3产物中的假设参数
Step 2: Python计算引擎独立复现利润预测和目标价
Step 3: Python生成calc_verify产物文件
Step 4: AI加载calc_verifier角色，复核假设合理性
Step 5: AI标注差异>5%的项到RALPH.known_limitations
```

### 10.5 S5 风险审核 — AI角色：stock_reviewer

**v4.0变更：Q4 Step 11/12归属重新分配**

| 步骤 | 生成内容 | 归属 | 执行者 |
|------|---------|------|--------|
| 1 | Tier 1 硬性淘汰 | S5 | AI |
| 2-9 | 模块1-8 | S5 | AI（可选子Agent分组） |
| 10 | 审计门控 | S5 | AI |
| 11 | 审核结论 | S5 | AI |
| 12 | 执行证据块 | S5 | AI |
| 13 | Q4整体门控 | S5 | Python脚本 |
| — | ~~Step 11 独立审计轮~~ | **S6** | **子Agent** |
| — | ~~Step 12 Python整合验证~~ | **S6后** | **Python脚本** |

**说明**: Q4模板中的"独立审计轮"和"Python整合验证"不属于S5，而是S6和后续自动化步骤。

### 10.6 S6 Fresh Context反向审计 — 子Agent

**v4.0核心重构：从跨会话改为子Agent**

```
Step 1: Orchestrator完成S5
Step 2: Orchestrator生成kit文件
Step 3: Orchestrator启动子Agent
Step 4: 子Agent执行反向审计（独立上下文）
Step 5: 子Agent写入fresh_context.json
Step 6: Orchestrator读取结果，判断是否有颠覆性错误
Step 7: 无 → 继续S7；有 → 触发用户介入点2
Step 8: Python整合验证（自动化脚本，非AI）
```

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

## 十三、数据获取层

### 13.1 职责边界（v4.0明确）

| 数据类型 | 获取方式 | 说明 |
|---------|---------|------|
| 股价/指数/成交量 | **AI: SearchWeb** | 搜索关键词如"上证指数20260523收盘" |
| 财务报表 | **AI: SearchWeb/FetchURL** | 搜索关键词如"贵州茅台2025年报净利润" |
| 板块数据 | **AI: SearchWeb** | 搜索关键词如"申万一级行业20260523涨幅" |
| 政策/新闻/公告 | **AI: SearchWeb/FetchURL** | 搜索关键词或指定URL获取 |
| 数据缓存 | Python: search_cache.py | 缓存已搜索数据，避免重复查询 |
| 数据验证 | Python: cross_validator.py | 同一指标多源搜索，比对一致性 |
| 公司公告深度 | AI: FetchURL | AI可直接读取网页 |
| 行业知识 | AI: 知识库引用 | AI加载知识库文件 |

### 13.2 数据获取新范式：AI搜索为主，Python辅助为辅

**v4.x核心变更**: 由于akshare访问限制，系统**完全放弃**Python API调用获取金融数据，改为**AI通过SearchWeb/FetchURL直接联网查询**。

**数据流变化**:
```
传统模式（已废弃）:  Python → akshare API → 结构化JSON → AI使用
v4.x新模式:        AI → SearchWeb/FetchURL → 非结构化文本 → AI提取 → Python缓存/验证
```

**新模式的优势**:
- 无API访问限制（akshare/tushare被封不影响）
- 数据来源更广泛（可获取新闻、政策、研报等非结构化信息）
- AI可直接理解数据上下文（如"今日大盘冲高回落"比单纯数字更有分析价值）

**新模式的挑战**:
- 数据非结构化，提取可能有偏差
- 不同搜索返回的同一指标可能有差异
- 搜索速度较慢（每次搜索数秒）
- 依赖网络连接

### 13.3 Python数据层组件（搜索缓存+验证）

#### 13.3.1 search_cache.py — 搜索缓存

```python
# agent_runtime/data_layer/search_cache.py

import json
import hashlib
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

class SearchCache:
    """
    搜索缓存系统。
    
    缓存两层数据：
    1. 原始搜索结果（SearchWeb返回的原始文本/HTML）
    2. 提取后的结构化数据（LLM从原始结果中提取的标准化数据）
    
    TTL策略：
    - 市场数据（股价/指数）: 15分钟（盘中）/ 当天收盘后永久
    - 财务数据: 1天（财报发布后不频繁变更）
    - 新闻/政策: 30分钟（快速变化）
    """
    
    TTL_MAP = {
        "market_intraday": 900,    # 15分钟（盘中）
        "market_eod": 86400,       # 1天（收盘后）
        "financial": 86400,        # 1天
        "news": 1800,              # 30分钟
        "policy": 3600,            # 1小时
    }
    
    def __init__(self, cache_dir: str = "data/cache"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.raw_dir = self.cache_dir / "raw"
        self.raw_dir.mkdir(exist_ok=True)
        self.extracted_dir = self.cache_dir / "extracted"
        self.extracted_dir.mkdir(exist_ok=True)
    
    def get(self, query_hash: str, data_type: str, use_extracted: bool = True) -> Optional[dict]:
        """
        获取缓存数据。
        
        Args:
            query_hash: 搜索查询的哈希值
            data_type: 数据类型（market/financial/news/policy）
            use_extracted: True=返回提取后的结构化数据，False=返回原始搜索文本
        """
        target_dir = self.extracted_dir if use_extracted else self.raw_dir
        cache_file = target_dir / f"{query_hash}.json"
        
        if not cache_file.exists():
            return None
        
        with open(cache_file, 'r', encoding='utf-8') as f:
            meta = json.load(f)
        
        # 检查TTL
        ttl = self.TTL_MAP.get(data_type, 3600)
        age = (datetime.now() - datetime.fromisoformat(meta["cached_at"])).seconds
        if age > ttl:
            return None
        
        return meta["data"]
    
    def set_raw(self, query: str, query_hash: str, raw_result: str, data_type: str):
        """缓存原始搜索结果"""
        cache_file = self.raw_dir / f"{query_hash}.json"
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump({
                "cached_at": datetime.now().isoformat(),
                "query": query,
                "data_type": data_type,
                "data": raw_result
            }, f, ensure_ascii=False, indent=2)
    
    def set_extracted(self, query_hash: str, extracted_data: dict, data_type: str, sources: list):
        """缓存提取后的结构化数据"""
        cache_file = self.extracted_dir / f"{query_hash}.json"
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump({
                "cached_at": datetime.now().isoformat(),
                "data_type": data_type,
                "data": extracted_data,
                "sources": sources,  # 数据来源URL列表
                "extracted_by": "llm"  # 提取方式标记
            }, f, ensure_ascii=False, indent=2)
    
    def hash_query(self, query: str) -> str:
        """生成查询的哈希值"""
        return hashlib.md5(query.encode('utf-8')).hexdigest()[:16]
```

#### 13.3.2 data_extractor.py — 数据提取辅助

```python
# agent_runtime/data_layer/data_extractor.py

import re
from typing import Dict, Any, Optional

class DataExtractor:
    """
    数据提取辅助工具。
    
    从非结构化的SearchWeb返回文本中，提取结构化金融数据。
    可作为extract_outputs.py的辅助组件使用。
    
    设计原则：
    1. 不替代LLM的提取能力（LLM理解上下文更准确）
    2. 作为LLM提取后的校验和标准化工具
    3. 提供常见金融数据的正则提取模式
    """
    
    # 常见金融数据正则模式
    PATTERNS = {
        "stock_price": r'([\d\.]+)\s*元',  # 股价
        "index_points": r'(\d{3,5}\.\d{2})',  # 指数点位
        "pe_ratio": r'PE[比率]*[:\s]*([\d\.]+)',  # PE
        "pb_ratio": r'PB[比率]*[:\s]*([\d\.]+)',  # PB
        "change_pct": r'([\-\+]?[\d\.]+)%',  # 涨跌幅
        "volume": r'(\d+\.?\d*)\s*[万亿]?手',  # 成交量
        "market_cap": r'市值[:\s]*([\d\.]+)\s*[万亿]?',  # 市值
    }
    
    def extract_numeric(self, text: str, field: str) -> Optional[float]:
        """从文本中提取指定类型的数值"""
        if field not in self.PATTERNS:
            return None
        pattern = self.PATTERNS[field]
        matches = re.findall(pattern, text)
        if matches:
            try:
                return float(matches[0])
            except ValueError:
                return None
        return None
    
    def standardize_stock_data(self, raw_text: str, stock_code: str) -> dict:
        """
        标准化个股数据。
        从搜索文本中提取常见指标，返回标准化字典。
        """
        return {
            "code": stock_code,
            "price": self.extract_numeric(raw_text, "stock_price"),
            "pe": self.extract_numeric(raw_text, "pe_ratio"),
            "pb": self.extract_numeric(raw_text, "pb_ratio"),
            "change_pct": self.extract_numeric(raw_text, "change_pct"),
            "raw_excerpt": raw_text[:500],  # 保留原始文本摘录
        }
    
    def standardize_index_data(self, raw_text: str, index_name: str) -> dict:
        """标准化指数数据"""
        return {
            "name": index_name,
            "points": self.extract_numeric(raw_text, "index_points"),
            "change_pct": self.extract_numeric(raw_text, "change_pct"),
            "raw_excerpt": raw_text[:500],
        }
```

#### 13.3.3 cross_validator.py — 交叉验证

```python
# agent_runtime/data_layer/cross_validator.py

from typing import List, Dict, Any
from dataclasses import dataclass

@dataclass
class ValidationResult:
    field: str                    # 验证字段（如"收盘价"）
    query1: str                   # 第一次搜索query
    query2: str                   # 第二次搜索query
    value1: Any                   # 第一次提取值
    value2: Any                   # 第二次提取值
    diff_pct: float               # 差异百分比
    status: str                   # PASS / WARN / FAIL
    threshold: float              # 阈值

class CrossValidator:
    """
    交叉验证器：对同一指标进行多次独立搜索，比对结果一致性。
    
    核心逻辑：
    1. 对同一指标使用不同query搜索（如"上证指数收盘" vs "沪指今日收盘"）
    2. 从两次搜索结果中独立提取数值
    3. 比对差异，差异>threshold则标记WARN/FAIL
    4. 记录验证结果到RALPH
    
    使用场景：
    - S1数据基座：关键宏观数据（CPI、M2、指数收盘）
    - S3财报深读：核心财务数据（净利润、营收、PE）
    - S5估值复核：目标价、赔率计算输入数据
    """
    
    def __init__(self, threshold: float = 0.05):
        self.threshold = threshold  # 默认5%差异阈值
    
    def validate_numeric(self, field: str, query1: str, query2: str,
                        value1: float, value2: float) -> ValidationResult:
        """
        验证两个数值的一致性。
        
        Args:
            field: 字段名称
            query1/query2: 两次搜索的query
            value1/value2: 提取的数值
        """
        if value1 is None or value2 is None:
            return ValidationResult(
                field=field, query1=query1, query2=query2,
                value1=value1, value2=value2,
                diff_pct=None, status="FAIL", threshold=self.threshold
            )
        
        if value1 == 0:
            diff_pct = abs(value2) * 100
        else:
            diff_pct = abs(value1 - value2) / abs(value1)
        
        if diff_pct <= self.threshold:
            status = "PASS"
        elif diff_pct <= self.threshold * 2:
            status = "WARN"
        else:
            status = "FAIL"
        
        return ValidationResult(
            field=field, query1=query1, query2=query2,
            value1=value1, value2=value2,
            diff_pct=diff_pct, status=status, threshold=self.threshold
        )
    
    def generate_validation_report(self, results: List[ValidationResult]) -> dict:
        """生成交叉验证报告"""
        total = len(results)
        passed = sum(1 for r in results if r.status == "PASS")
        warned = sum(1 for r in results if r.status == "WARN")
        failed = sum(1 for r in results if r.status == "FAIL")
        
        return {
            "total_validated": total,
            "passed": passed,
            "warned": warned,
            "failed": failed,
            "pass_rate": passed / total if total > 0 else 0,
            "failures": [
                {"field": r.field, "value1": r.value1, "value2": r.value2, "diff_pct": r.diff_pct}
                for r in results if r.status == "FAIL"
            ]
        }
```

#### 13.3.4 search_logger.py — 搜索审计日志

```python
# agent_runtime/data_layer/search_logger.py

import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional

class SearchLogger:
    """
    搜索审计日志。
    
    记录每一次AI的SearchWeb/FetchURL调用：
    - 查询时间
    - 查询关键词/URL
    - 返回结果摘要
    - 数据来源URL
    - 使用Stage（S1/S2/S3等）
    - 数据可信度标注
    
    用途：
    1. 审计追踪（数据从哪里来？）
    2. 重复搜索检测（避免同一query多次搜索）
    3. 数据质量分析（哪些query返回的结果质量差？）
    4. 成本估算（搜索次数统计）
    """
    
    def __init__(self, log_dir: str = "data/logs"):
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.log_file = self.log_dir / "search_log.jsonl"
    
    def log_search(self, query: str, stage: str, tool: str = "SearchWeb",
                   result_summary: str = "", sources: List[str] = None,
                   duration_ms: int = 0, status: str = "success"):
        """记录一次搜索"""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "stage": stage,
            "tool": tool,
            "query": query,
            "result_summary": result_summary[:200],  # 截断
            "sources": sources or [],
            "duration_ms": duration_ms,
            "status": status
        }
        with open(self.log_file, 'a', encoding='utf-8') as f:
            json.dump(entry, f, ensure_ascii=False)
            f.write('\n')
    
    def get_search_count(self, date_str: str, stage: Optional[str] = None) -> int:
        """统计某日的搜索次数"""
        count = 0
        if not self.log_file.exists():
            return 0
        with open(self.log_file, 'r', encoding='utf-8') as f:
            for line in f:
                entry = json.loads(line.strip())
                if entry["timestamp"].startswith(date_str):
                    if stage is None or entry["stage"] == stage:
                        count += 1
        return count
    
    def get_unique_queries(self, date_str: str) -> List[str]:
        """获取某日的唯一查询列表"""
        queries = set()
        if not self.log_file.exists():
            return []
        with open(self.log_file, 'r', encoding='utf-8') as f:
            for line in f:
                entry = json.loads(line.strip())
                if entry["timestamp"].startswith(date_str):
                    queries.add(entry["query"])
        return sorted(queries)
```

### 13.4 AI搜索策略指南

> **本节供AI角色层参考**：各Stage分析师如何高效使用SearchWeb获取数据。

#### 13.4.1 搜索query设计规范

| 数据类型 | 推荐Query模板 | 示例 |
|---------|-------------|------|
| 指数收盘 | `{指数名称}{日期}收盘点位` | "上证指数2026年5月23日收盘" |
| 个股股价 | `{股票名称/代码}{日期}收盘价` | "贵州茅台600519今日收盘价" |
| 财务数据 | `{公司名}{年度/季度}净利润/营收` | "贵州茅台2025年年报净利润" |
| 宏观数据 | `{指标名称}{日期}` | "中国4月CPI同比" |
| 板块数据 | `{板块名}{日期}涨跌幅` | "申万半导体行业2026年5月23日涨幅" |
| 资金流向 | `{日期}北向资金流向` | "5月23日北向资金净流入" |
| 政策信息 | `{关键词}最新政策` | "证监会最新减持新规" |
| 公司公告 | `{公司名}最新公告` | "宁德时代最新公告" |

#### 13.4.2 数据可信度分级（L1/L2/L3）

由于数据来源从API变为搜索，原有的L1/L2/L3定义需要调整：

| 级别 | 定义 | 搜索策略 | 可信度 |
|------|------|---------|--------|
| **L1** | 单一来源搜索 | AI通过1次SearchWeb获取 | 基础，需验证 |
| **L2** | 多源交叉验证 | 同一指标用2个不同query搜索，Python cross_validator比对 | 较高 |
| **L3** | 官方源直接访问 | AI通过FetchURL访问交易所/央行/公司官网 | 最高 |

**验证升级规则**：
- 所有关键数据（用于计算目标价、仓位系数的数值）必须达到**L2**（交叉验证）
- 涉及买入/卖出决策的核心假设必须达到**L3**（官方源确认）
- 仅用于背景描述的定性数据可接受L1

#### 13.4.3 各Stage搜索次数预算

由于SearchWeb每次调用消耗时间和token，设定预算上限：

| Stage | 建议搜索次数 | 必须交叉验证的数据 |
|-------|-------------|-------------------|
| S1 | 12-20次 | 指数收盘、CPI、M2、PMI、美债收益率 |
| S2 | 10-15次 | 板块涨跌幅、资金流向TOP5 |
| S3 | 15-25次/只 | 股价、PE/PB、净利润、营收 |
| S5 | 8-12次/只 | 目标价复核、公告核查 |
| S6 | 5-10次 | 颠覆性错误核查 |
| S7 | 5-8次 | 前日推荐表现、市场回顾 |

**单次流水线总计**: 约80-120次SearchWeb调用

**优化策略**：
1. 批量搜索：一个query获取多个相关指标（如"上证指数+创业板指+科创50 收盘"）
2. 缓存优先：每次搜索前检查search_cache
3. 避免重复：同一指标在同一天不重复搜索
4. 摘要搜索：使用"摘要"关键词获取精简结果

### 13.5 数据质量保障机制

#### 13.5.1 搜索→缓存→提取→验证 完整流程

```
AI需要获取某数据
    │
    ├── Step 1: 检查search_cache
    │   ├── 缓存命中 → 返回缓存数据
    │   └── 缓存未命中 → 继续
    │
    ├── Step 2: AI执行SearchWeb（第1次搜索）
    │   ├── 获取原始文本
    │   ├── Python保存到search_cache（raw）
    │   └── search_logger记录日志
    │
    ├── Step 3: AI从文本中提取结构化数据
    │   ├── Python data_extractor辅助提取
    │   └── 保存到search_cache（extracted）
    │
    ├── Step 4（关键数据）: 交叉验证
    │   ├── AI用不同query执行第2次搜索
    │   ├── Python cross_validator比对两次结果
    │   ├── 差异<5% → 通过，使用平均值
    │   ├── 差异5-10% → 警告，标注"数据存在不确定性"
    │   └── 差异>10% → 失败，触发L3验证（FetchURL官方源）
    │
    └── Step 5: 数据进入报告，标注验证级别
```

#### 13.5.2 数据异常处理

| 异常场景 | 检测方式 | 处理策略 |
|---------|---------|---------|
| 搜索结果为空 | AI判断 | 换query重试2次，仍空则标注"数据缺失" |
| 提取数值为None | data_extractor返回空 | 手动搜索或标注"待确认" |
| 交叉验证差异>10% | cross_validator标记FAIL | 触发L3（FetchURL官方源）或用户介入 |
| 数据明显异常（PE为负/股价0元） | data_validator范围检查 | 标记为异常，要求AI重新搜索 |
| 搜索结果与常识矛盾 | template_gate检查 | 要求AI重新搜索并解释 |

#### 13.5.3 数据持久化规范

每次分析完成后，所有原始搜索结果应归档：

```
data/search_archive/{DATE}/
  search_log.jsonl          # 搜索审计日志
  raw/
    {hash1}.json            # 原始搜索结果1
    {hash2}.json            # 原始搜索结果2
    ...
  extracted/
    {hash1}.json            # 提取后的结构化数据1
    ...
  validated/
    cross_validation_report.json  # 交叉验证报告
```

**用途**：
- 日后审计时可追溯数据来源
- 回测时可核查原始数据
- 争议时可复查搜索过程

### 13.6 对产物Schema的影响

由于数据获取方式变化，产物Schema需增加数据溯源字段：

```python
# agent_runtime/schemas/base.py

from pydantic import BaseModel, Field
from typing import List, Optional

class DataSource(BaseModel):
    """数据来源记录"""
    field: str                      # 字段名（如"收盘价"）
    query: str                      # 搜索query
    source_urls: List[str] = []     # 来源URL
    verify_level: str = "L1"        # L1/L2/L3
    cross_validated: bool = False   # 是否经过交叉验证
    raw_excerpt: str = ""           # 原始文本摘录（<200字）
    cached_at: str = ""             # 缓存时间

class DataProduct(BaseModel):
    """带数据溯源的产物基类"""
    meta: dict = Field(default_factory=dict)
    data_sources: List[DataSource] = Field(
        default_factory=list,
        description="所有关键数据的来源记录"
    )
```

**每个Stage产物必须包含的关键数据溯源**：
- S1: 指数收盘、CPI、M2、PMI、美债收益率的数据来源
- S2: 板块涨跌幅、资金流向的数据来源
- S3: 个股PE/PB/净利润/营收的数据来源
- S5: 目标价复核、公告核查的数据来源

**执行证据块新增要求**：
```markdown
执行证据：
- 联网搜索次数：[N]次
- 交叉验证次数：[N]次（关键数据）
- L3官方源确认：[N]次
- 数据异常标注：[N]处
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
| 定义产物Schema | `agent_runtime/schemas/*.py` | P0 |
| 实现数据获取层 | `agent_runtime/data_layer/` | P0 |
| 实现template_gate | `tools/template_gate.py` | P0 |
| 实现extract_outputs | `tools/extract_outputs.py` | P0 |
| 编写prompt模板 | `.kimi/prompts/*.md` | P0 |
| 编写子Agent kit模板 | `.kimi/prompts/sub-agent/*.md` | P0 |

### Phase 2: AI角色层验证（第3-4周）

| 任务 | 产物 |
|------|------|
| 验证Orchestrator提示词 | 完整流水线空转（mock数据） |
| 验证S1角色提示词 | 生成完整Q1报告 |
| 验证S2角色提示词 | 生成完整Q2报告 |
| 验证子Agent协议 | S3批量、S6审计测试 |
| 集成测试 | 端到端S1→S3 |

### Phase 3: 全流程验证（第5-6周）

| 任务 | 产物 |
|------|------|
| 验证S3-S5 | 个股+审核完整报告 |
| 验证S6子Agent | Fresh Context审计 |
| 验证S4计算引擎 | 外部复现 |
| 验证S7-S8 | 回测+报告整合 |
| 全流程端到端测试 | 完整分析某日行情 |

### Phase 4: 优化与文档（第7-8周）

| 任务 | 产物 |
|------|------|
| 性能优化 | 上下文管理、批次策略 |
| 错误处理 | 降级方案、异常恢复 |
| 操作手册 | README.md |
| 验收测试 | pytest全部通过 |

---

## 十六、附录

### A. 核心文件清单

（同v3.0，略）

### B. 与v3.0关键变更对照表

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

### C. LangChain / LangGraph 评估报告

#### 评估结论：当前不推荐，未来可迁移

| 维度 | 评估 | 说明 |
|------|------|------|
| 运行环境 | ❌ 不适配 | Kimi CLI交互模式无法直接运行LangGraph |
| LLM抽象 | ❌ 不适配 | LangChain封装OpenAI API，Kimi CLI非标准API |
| 工作流编排 | ✅ 高度契合 | StateGraph可建模S1-S8流水线 |
| 状态管理 | ✅ 有用 | 持久化状态图与RALPH理念一致 |
| 子图 | ✅ 有用 | 子图 ≈ 子Agent |
| 学习成本 | ⚠️ 中等 | 需学习LangGraph DSL |
| 依赖风险 | ⚠️ 存在 | 版本迭代快，可能引入breaking changes |

#### 不引入的核心原因

1. **运行环境不匹配**: 用户当前在Kimi CLI中与AI交互，LangGraph需要独立的Python进程持续运行。若未来迁移到"Python程序通过API调用LLM"模式，LangGraph将是优秀选择。

2. **复杂度收益比低**: 当前8阶段流水线用Enum+dict状态机足够，引入LangGraph增加学习成本。

3. **Kimi CLI Agent工具已满足需求**: 子Agent隔离 = LangGraph子图；AI角色切换 = LangGraph节点；文件系统持久化 = LangGraph checkpoint。

#### 预留迁移路径

若未来需要迁移到LangGraph：

```python
# 预留的LangGraph状态定义（与当前RALPH兼容）

from typing import TypedDict

class StockAIState(TypedDict):
    date: str
    current_stage: str  # "S1" / "S2" / ...
    products: dict      # {stage: product_json}
    digests: dict       # {stage: digest_text}
    ralph_state: dict   # 与当前RALPH.json格式一致
    gate_results: list
    user_interventions: list
```

**迁移时机建议**: 
- 当系统从"AI交互驱动"演进为"全自动程序驱动"时
- 当需要通过标准API（非Kimi CLI）调用LLM时
- 当需要更复杂的条件分支、循环、人机交互节点时

### D. 已知限制

| 编号 | 限制 | 缓解措施 |
|------|------|---------|
| L1 | LLM上下文不可逆 | 启发式分段、子Agent隔离 |
| L2 | template_gate依赖自我声明 | 过程检查+产物交叉验证 |
| L3 | 子Agent产物质量不可控 | kit严格最小化、明确输出格式 |
| L4 | Windows无法后台运行 | 提醒+手动触发 |
| L5 | Token估算不精确 | 保守安全余量 |
| L6 | 计算引擎GIGO | LLM复核假设、标注偏差 |
| L7 | 子Agent失败不通知父Agent | Orchestrator轮询检查产物文件 |

---

> **架构方案 v4.0 完成。**
> **本方案响应了用户3项核心反馈，修正了v3.0中的15项问题。**
> **关键改进：AI角色层与工具脚本层分离、S6子Agent模式、Orchestrator定位修正。**
> **可作为AI逐步生成实现的权威蓝图。**
