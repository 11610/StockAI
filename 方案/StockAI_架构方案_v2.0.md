# StockAI 多Agent自动编排架构方案 v2.0

> **状态**: 审核完善版，待实现
> **日期**: 2026-05-23
> **前序版本**: v1.0
> **核心原则**: 八阶段串行流水线 + 文件系统持久化 + 上下文按需加载 + 断点恢复
> **执行模式**: 当前对话中由总指挥Agent逐阶段调度，产物持久化到文件系统，非当前Stage产物按需从文件加载而非常驻上下文

---

## 一、版本说明与文档定位

本文档是 AI 生成实现的**唯一权威蓝图**。所有代码、配置、产物的生成必须与此文档保持一致。

**与 v1.0 的关键差异**:
1. **Stage 编号统一为整数 1-8**，消除小数点编号和 Q4 模板内部 Stage 的命名冲突
2. **新增上下文管理策略**：明确 256K 上下文的分配规则，避免溢出
3. **RALPH 状态改为 JSON 主存储 + Markdown 渲染视图**，解决机器更新难题
4. **新增项目目录结构、技术栈、实现路线图**，使 AI 可逐步生成
5. **新增断点恢复机制**，应对会话中断
6. **Q1-Q5 步骤数标题与实际行数严格对应**
7. **明确 `.kimi/agents/` 配置仅作为 Prompt 模板库**，不触发独立进程
8. **所有被引用但已删除的脚本功能已重新分配或明确替代方案**

---

## 二、架构总览

### 2.1 核心架构图

```
用户输入: "分析今日行情"
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      总指挥Agent（当前对话中直接执行）                         │
│  状态机: idle → s1_macro → s2_sector → s3_stock → s3.5_calc → s4_review    │
│          → s4.5_fresh → s5_backtest → s6_report → done                      │
│  上下文策略: 当前Stage产物常驻 + 上游关键摘要 + RALPH状态                     │
│  非当前Stage产物: 从文件系统按需读取，不常驻上下文                             │
└─────────────────────────────────────────────────────────────────────────────┘
    │
    ├── Stage 1: macro_analyst ───────────────→ data/products/{DATE}/macro.json
    │              逐Tier生成 → 每Tier后template_gate检查 → PASS才下一步
    │
    ├── Stage 2: sector_scout ────────────────→ data/products/{DATE}/sector.json
    │              多板块一次性处理（当前对话内）
    │              逐Tier生成 → 每Tier后template_gate检查 → PASS才下一步
    │
    ├── Stage 3: stock_picker ────────────────→ data/products/{DATE}/stock.json
    │              多候选分块处理（当前对话内，每批3只）
    │              逐Step生成 → 每Step后template_gate检查 → PASS才下一步
    │
    ├── Stage 3.5: calc_verifier ─────────────→ data/products/{DATE}/calc_verify/{CODE}.json
    │              逐只标的切换角色验算（仅加载该标的财务数据，不保留全历史）
    │
    ├── Stage 4: stock_reviewer ──────────────→ data/products/{DATE}/review.json
    │              Stage1硬性淘汰 → Stage2逐模块审计
    │              每模块后template_gate检查 → PASS才下一步
    │
    ├── Stage 4.5: fresh_context_auditor ─────→ data/products/{DATE}/fresh_context.json
    │              反向审计员角色，仅接收最小上下文（原始数据+结论）
    │              刻意不参考前序分析推理过程，模拟Fresh Context效果
    │
    ├── Stage 5: backtest_feedback ───────────→ data/products/{DATE}/feedback.json
    │              次日收盘后触发（或用户手动触发）
    │              逐Tier生成 → 每Tier后template_gate检查
    │
    └── Stage 6: report ──────────────────────→ reports/{DATE}/daily_report.md
                   本地整合全部产物 → 交付最终报告 + data/products/{DATE}/report_product.json

    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      质量层 — "马夫的鞭子"即时检查                             │
│  template_gate.py 每Tier/Step输出后自动运行（Orchestrator子进程调用）          │
│  FAIL → 重做该部分（阻塞），错误详情写入 data/feedback/gate_fail_{stage}.json │
│  PASS → 更新 RALPH.json，继续下一步                                           │
└─────────────────────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         产物层 (Products)                                    │
│  extract_outputs.py: Markdown报告 → JSON产物（每Stage完成后自动触发）         │
│  data/products/{DATE}/                                                      │
│    ├── macro.json / sector.json / stock.json / review.json                  │
│    ├── calc_verify/                                                         │
│    ├── fresh_context.json                                                   │
│    ├── feedback.json                                                        │
│    └── report_product.json                                                  │
│  data/ralph/{DATE}_RALPH.json ← 机器可读写状态中心                          │
│  data/ralph/{DATE}_RALPH.md   ← 人类可读渲染视图                            │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 2.2 八阶段执行单元构成（示例：5板块8候选）

| Stage | 角色 | 执行单元数 | 执行方式 | 产物路径 |
|-------|------|----------|---------|---------|
| 1 | macro_analyst | 1 | 当前对话内逐Tier生成 | `data/products/{DATE}/macro.json` |
| 2 | sector_scout | 5板块 | 当前对话内一次性处理 | `data/products/{DATE}/sector.json` |
| 3 | stock_picker | 8候选分3批 | 当前对话内分块处理 | `data/products/{DATE}/stock.json` |
| 3.5 | calc_verifier | 8只标的 | 当前对话内逐只切换角色，每次仅加载该标的数据 | `data/products/{DATE}/calc_verify/{CODE}.json` |
| 4 | stock_reviewer | 1 | 当前对话内逐模块审计 | `data/products/{DATE}/review.json` |
| 4.5 | fresh_context_auditor | 4个维度 | 当前对话内以审计员角色审查，最小上下文 | `data/products/{DATE}/fresh_context.json` |
| 5 | backtest_feedback | 1 | 当前对话内逐Tier生成 | `data/products/{DATE}/feedback.json` |
| 6 | report | 1 | 本地整合 | `reports/{DATE}/daily_report.md` |

**注**: 
- "当前对话内完成"指：总指挥Agent在当前 Kimi CLI 会话中，通过角色切换（系统提示词变更）完成各 Stage，**不通过 `Agent` 工具启动子进程**。
- 各 Stage 产物立即写入文件系统，**非当前 Stage 的产物不保留在上下文中**，Orchestrator 通过文件读取按需加载。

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
├── .kimi/                             # Kimi CLI 配置（仅Prompt模板，不触发独立Agent）
│   ├── config.toml                    # Kimi CLI 配置
│   ├── prompts/                       # 各角色系统提示词模板
│   │   ├── daily-commander.md         # 总指挥系统提示词
│   │   ├── macro-analyst.md           # 宏观分析师提示词
│   │   ├── sector-scout.md            # 板块侦察员提示词
│   │   ├── stock-picker.md            # 个股筛选员提示词
│   │   ├── calc-verifier.md           # 计算验算员提示词
│   │   ├── stock-reviewer.md          # 风险审核员提示词
│   │   ├── fresh-context-auditor.md   # 反向审计员提示词
│   │   └── backtest-feedback.md       # 回测反馈员提示词
│   └── agents/                        # 【仅作模板备份，不激活】
│       └── README.md                  # 说明：本目录YAML仅备份，不由Kimi CLI调度
│
├── agent_runtime/                     # 运行时核心代码
│   ├── __init__.py
│   ├── daily_commander/               # 总指挥模块
│   │   ├── __init__.py
│   │   ├── orchestrator.py            # 八阶段状态机 + 调度逻辑（核心）
│   │   ├── entry.py                   # CLI入口：交易日检查、参数解析
│   │   ├── context_manager.py         # 上下文管理器（256K预算分配）
│   │   └── checkpoint.py              # 断点保存/恢复
│   ├── schemas/                       # 产物JSON Schema定义
│   │   ├── __init__.py
│   │   ├── macro_schema.py            # Q1产物Schema（Pydantic模型）
│   │   ├── sector_schema.py           # Q2产物Schema
│   │   ├── stock_schema.py            # Q3产物Schema
│   │   ├── review_schema.py           # Q4产物Schema
│   │   ├── feedback_schema.py         # Q5产物Schema
│   │   ├── calc_verify_schema.py      # 验算产物Schema
│   │   └── report_schema.py           # 最终报告Schema
│   ├── services/                      # 各Stage业务逻辑（被Orchestrator调用）
│   │   ├── __init__.py
│   │   ├── macro_service.py           # Stage 1: 宏观分析
│   │   ├── sector_service.py          # Stage 2: 板块分析
│   │   ├── stock_service.py           # Stage 3: 个股筛选
│   │   ├── calc_verify_service.py     # Stage 3.5: 计算验算
│   │   ├── review_service.py          # Stage 4: 风险审核
│   │   ├── fresh_context_service.py   # Stage 4.5: 反向审计
│   │   └── backtest_service.py        # Stage 5: 回测修正
│   └── ralph/                         # RALPH状态管理中心
│       ├── __init__.py
│       ├── state_manager.py           # RALPH.json读写 + 状态转换
│       └── renderer.py                # RALPH.json → RALPH.md渲染器
│
├── tools/                             # 工具脚本
│   ├── template_gate.py               # 模板门控（"马夫的鞭子"）
│   ├── extract_outputs.py             # Markdown → JSON产物提取
│   ├── incremental_pipeline.py        # 增量生成流水线（通用，Q1-Q5复用）
│   ├── auto_scheduler.py              # 调度辅助
│   └── discipline_checker.py          # 执行纪律检查器
│
├── 审计/                              # 质量审计脚本
│   └── quality_gates/                 # 各阶段门控脚本
│       ├── __init__.py
│       ├── q1_macro_gate.py           # Q1门控（原quality_gate.py V2.1）
│       ├── q2_sector_gate.py          # Q2门控（V3.0）
│       ├── q3_stock_gate.py           # Q3门控（V3.0）
│       ├── q4_review_gate.py          # Q4门控（V2.3）
│       ├── q5_backtest_gate.py        # Q5门控（V2.2）
│       ├── gate_checker.py            # 通用门控基底（V5）
│       └── pre_delivery_checklist.py  # 交付前总检
│
├── data/                              # 数据目录（gitignored）
│   ├── products/                      # 结构化产物
│   │   └── YYYY-MM-DD/                # 按日期组织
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
│   │   └── {DATE}_RALPH.json          # 机器主存储
│   │   └── {DATE}_RALPH.md            # 人类可读视图
│   ├── checkpoint/                    # 断点状态
│   │   └── {DATE}_checkpoint.json
│   ├── feedback/                      # 门控失败反馈
│   │   └── gate_fail_{stage}.json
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
├── 模板/                              # 分析模板
│   ├── Q1_宏观方向_标准模板.md
│   ├── Q2_板块分析_标准模板.md
│   ├── Q2_板块评分_标准模板.md
│   ├── Q3_个股筛选_标准模板.md
│   ├── Q4_风险审核_标准模板_v2.md
│   └── Q5_回测验证_标准模板_V1.0.md
│
├── 金融分析知识库/                    # 投资框架知识库
│   ├── 五维执行框架_v5.2_终极版.md
│   ├── 质量优先执行纪律_v2.0.md
│   ├── 商业模式评级体系_v1.0.md
│   ├── 公司治理结构风险权重因子体系_v1.0.md
│   ├── 宏观风险与支撑压力计算模型_v1.0.md
│   └── factor_mining_system_review_v4_formula_guide.md
│
└── tests/                             # 测试目录
    ├── __init__.py
    ├── test_orchestrator.py
    ├── test_context_manager.py
    ├── test_ralph_state.py
    ├── test_template_gate.py
    ├── test_schemas.py
    └── fixtures/                      # 测试数据
        └── sample_macro_product.json
```

---

## 四、技术栈

| 层级 | 技术/工具 | 版本要求 | 说明 |
|------|----------|---------|------|
| 语言 | Python | 3.9+ | 核心运行时 |
| 数据验证 | Pydantic | 2.x | 产物Schema定义与校验 |
| CLI框架 | Click 或 argparse | 内置 | 命令行入口 |
| 配置管理 | python-dotenv | 1.x | 从 `.env` 加载 API Key |
| 数据获取 | akshare | 最新 | A股数据（主） |
| 数据获取 | tushare | 1.2+ | A股数据（备） |
| Markdown处理 | markdown-it-py 或 mistletoe | 最新 | 报告解析（extract_outputs用） |
| 日志 | loguru | 最新 | 结构化日志 |
| 测试 | pytest | 7.x+ | 单元测试与集成测试 |
| Kimi CLI | kimi-code | 最新 | 对话执行环境 |
| Kimi工具 | SearchWeb / FetchURL / sequentialthinking | 内置 | 联网搜索与深度思考 |
| 版本控制 | git | 2.x+ | 产物与代码版本控制 |

**环境变量要求**（写入 `.env`，绝不提交 git）：
```bash
# 数据源API
TUSHARE_TOKEN=your_tushare_token
AKSHARE_NO_CACHE=false

# Kimi/LLM（如需要外部API调用）
KIMI_API_KEY=your_key

# 回测参数
BACKTEST_POSITION_SCALE_BULLISH=1.0
BACKTEST_POSITION_SCALE_BEARISH=0.8
```

---

## 五、数据流与产物体系

### 5.1 数据流图

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  外部数据源  │────→│   Services  │────→│  Markdown   │
│ akshare/    │     │ 各Stage业务  │     │   报告      │
│ tushare/    │     │   逻辑      │     │ (人类可读)  │
│ SearchWeb   │     └─────────────┘     └──────┬──────┘
└─────────────┘                                │
                                               ▼
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   RALPH     │←────│  JSON产物   │←────│ extract_    │
│   状态中心   │     │ (机器可读)   │     │ outputs.py  │
└─────────────┘     └──────┬──────┘     └─────────────┘
                           │
           ┌───────────────┼───────────────┐
           ▼               ▼               ▼
     ┌─────────┐    ┌─────────┐    ┌─────────┐
     │template_│    │ quality │    │ pre_    │
     │ gate.py │    │  gates  │    │delivery │
     │  (L1)   │    │  (L2)   │    │checklist│
     └─────────┘    └─────────┘    │  (L3)   │
                                   └─────────┘
```

### 5.2 产物路径规范

所有产物按日期组织在 `data/products/{DATE}/` 下：

```
data/products/{DATE}/
  macro.json              # Stage 1 产物
  sector.json             # Stage 2 产物
  stock.json              # Stage 3 产物
  calc_verify/            # Stage 3.5 产物
    000001.json
    600519.json
    ...
  review.json             # Stage 4 产物
  fresh_context.json      # Stage 4.5 产物
  feedback.json           # Stage 5 产物
  report_product.json     # Stage 6 产物
```

### 5.3 产物版本控制

同一日期可多次运行（重试、修正），产物带版本号：

```python
# 版本命名规则
macro_v1.json        # 首次生成
macro_v2.json        # 门控FAIL后重试
macro_final.json     # 最终交付版本（symlink或复制）

# Orchestrator 自动管理版本：
# - 每次重试前，将当前产物重命名为 v{N}
# - 最终PASS后，创建 {product}_final.json
# - 下游Stage始终读取 {product}_final.json
```

### 5.4 核心产物Schema示例（Stage 1: macro）

```python
# agent_runtime/schemas/macro_schema.py
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import date

class MacroProduct(BaseModel):
    """Stage 1 宏观分析产物"""
    meta: dict = Field(..., description="元数据")
    data_baseline_date: date = Field(..., description="数据基线日期T日")
    generated_at: str = Field(..., description="生成时间ISO格式")
    version: str = Field(default="v1", description="产物版本")
    
    tier1_data_foundation: dict = Field(..., description="Tier 1 数据基座")
    tier2_five_dimensions: dict = Field(..., description="Tier 2 五维框架")
    tier3_v51_audit: dict = Field(..., description="Tier 3 V5.1审计")
    tier4_direction_judgment: dict = Field(..., description="Tier 4 方向预判")
    
    execution_evidence: dict = Field(..., description="执行证据块")
    audit_complete: bool = Field(default=False, description="审计完成标记")
    gate_result: dict = Field(default={}, description="门控检查结果")
    
    # 跨阶段一致性字段
    position_coefficient: float = Field(..., ge=0, le=1, description="仓位系数")
    macro_score: float = Field(..., description="MacroScore总分")
    trend_strength: float = Field(..., description="TrendStrength")
    vol_state: str = Field(..., description="VolState判定")
    
    class Config:
        json_schema_extra = {
            "example": {
                "data_baseline_date": "2026-05-23",
                "position_coefficient": 0.65,
                "macro_score": 62.5,
                "trend_strength": 0.72,
                "vol_state": "中等波动"
            }
        }
```

所有 Schema 必须继承自 `BaseModel`，使用 Pydantic 进行运行时校验。

---

## 六、八阶段串行流水线

### 6.1 状态机定义

```python
# agent_runtime/daily_commander/orchestrator.py

from enum import Enum, auto

class PipelineStage(Enum):
    IDLE = auto()
    S1_MACRO = auto()           # Stage 1: 宏观分析
    S2_SECTOR = auto()          # Stage 2: 板块分析
    S3_STOCK = auto()           # Stage 3: 个股筛选
    S3_5_CALC = auto()          # Stage 3.5: 计算验算
    S4_REVIEW = auto()          # Stage 4: 风险审核
    S4_5_FRESH = auto()         # Stage 4.5: 反向审计
    S5_BACKTEST = auto()        # Stage 5: 回测修正
    S6_REPORT = auto()          # Stage 6: 报告整合
    DONE = auto()

class StageStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    GATE_FAIL = "gate_fail"
    NEED_RETRY = "need_retry"
    NEED_USER = "need_user_intervention"
    DONE = "done"
    SKIPPED = "skipped"
```

### 6.2 上游产物强制检查

每个 Stage 开始前，Orchestrator 执行 `require_upstream_product()`：

```python
def require_upstream_product(stage: PipelineStage, date_str: str) -> dict:
    """
    检查上游产物是否存在且有效。
    检查项：
    1. 文件存在性
    2. JSON可解析
    3. Pydantic Schema校验
    4. 内容非空（关键字段非None）
    5. 契约字段检查（如position_coefficient必须在[0,1]）
    
    不满足则抛出 StageDependencyError，Orchestrator 暂停执行并记录RALPH。
    """
    pass
```

### 6.3 跨阶段级联检查

```python
CASCADE_CHECKS = {
    "S1→S2": {
        "check": "Q2.position_coefficient <= Q1.position_coefficient + 0.05",
        "action_on_fail": "拒绝S2产物，要求修正仓位系数"
    },
    "S2→S3": {
        "check": "Q3候选池包含Q2.tier3_candidates; Q3不包含Q2.excluded_sectors",
        "action_on_fail": "调整候选池"
    },
    "S3→S4": {
        "check": "Q4根据valuation_model_source选择审核路径",
        "action_on_fail": "按路径执行"
    },
    "S3→S3.5": {
        "check": "推荐标的列表非空",
        "action_on_fail": "跳过S3.5，标记SKIPPED"
    },
    "S4→S4.5": {
        "check": "Q4审核通过的标的列表非空",
        "action_on_fail": "跳过S4.5，标记SKIPPED"
    },
    "S4.5→S5": {
        "check": "S4.5发现的颠覆性错误已处理或标记",
        "action_on_fail": "触发用户介入点2"
    },
    "跨报告数值": {
        "check": "目标价容差<5%、止损价容差<5%、仓位系数容差<0.02",
        "action_on_fail": "修正偏差或标注不一致原因"
    }
}
```

---

## 七、上下文管理策略（核心新增）

### 7.1 问题分析

v1.0 声称"全程保留完整上下文，不再截断"，但 `max_context_size=256K` 对于完整流水线远远不够：

| 内容 | 估算Tokens | 说明 |
|------|-----------|------|
| 系统提示词（总指挥+当前角色） | 3K | 恒定 |
| RALPH状态摘要 | 2K | 恒定 |
| 当前Stage产物（生成中） | 10-30K | 随生成增长 |
| 上游关键摘要（非常驻） | 5K | 按需加载 |
| template_gate反馈 | 2-5K | 失败时加载 |
| **预留余量** | **~50K** | 防止溢出 |
| **实际可用** | **~150K** | 用于当前Stage生成 |

### 7.2 上下文预算分配规则

```python
# agent_runtime/daily_commander/context_manager.py

CONTEXT_BUDGET = {
    "system_prompt": 4096,      # 系统提示词（固定）
    "ralph_summary": 2048,      # RALPH状态摘要（固定）
    "current_working": 81920,   # 当前Stage生成内容（80K，约300行中文）
    "upstream_digest": 5120,    # 上游产物摘要（5K，从文件读取）
    "feedback_buffer": 5120,    # 门控反馈（5K）
    "safety_margin": 20480,     # 安全余量（20K）
    # 总计: ~119K，预留 ~137K 给模型输出和Kimi内部开销
}

class ContextManager:
    """
    上下文管理器：确保任何时刻上下文不超过预算。
    策略：
    1. 非当前Stage产物不常驻上下文
    2. 上游产物通过digest()函数生成摘要（<5K）
    3. 大型数组（如8只标的详细数据）从文件读取，仅保留当前处理单元的详细数据
    4. 历史审计日志仅保留计数和结论，不保留完整文本
    5. 当检测到上下文接近上限时，触发compaction：将当前产物写入文件，重置工作区
    """
    
    def load_upstream_digest(self, stage: PipelineStage, date_str: str) -> str:
        """从文件读取上游产物，生成摘要（<5K tokens）"""
        pass
    
    def compaction(self, current_text: str) -> str:
        """上下文压缩：将当前产物持久化，返回重置后的工作区"""
        pass
```

### 7.3 各Stage的上下文加载策略

| Stage | 常驻上下文 | 按需加载（文件） | 不加载 |
|-------|-----------|----------------|--------|
| S1 宏观 | 系统提示词 + RALPH摘要 | 历史回测修正参数 | Q2-Q5任何内容 |
| S2 板块 | 系统提示词 + RALPH摘要 + Q1摘要（5K） | 回测参数 | Q3-Q5任何内容 |
| S3 个股 | 系统提示词 + RALPH摘要 + Q1摘要 + Q2摘要 | 当前批次标的详细数据 | 其他批次、Q4-Q5 |
| S3.5验算 | 系统提示词 + RALPH摘要 + **仅当前标的**财务数据 | 该标的Q3产物 | 其他标的、其他Stage |
| S4 审核 | 系统提示词 + RALPH摘要 + Q1摘要 + Q2摘要 + Q3摘要 | Q3详细产物（按需） | Q5 |
| S4.5审计 | 系统提示词 + RALPH摘要 + **最小上下文**（原始数据+结论） | 该维度审计所需原始数据 | 分析推理过程（刻意不加载） |
| S5 回测 | 系统提示词 + RALPH摘要 + 全部Stage摘要 | 历史跟踪数据 | — |
| S6 报告 | 系统提示词 + RALPH摘要 | 全部产物文件 | — |

**关键原则**: S3.5 和 S4.5 每次只处理一个单元（一只标的或一个审计维度），处理完后立即将结果写入文件，**从上下文中清除该单元的详细数据**，再加载下一个单元。

---


## 八、质量门控体系

### 8.1 四层检查架构

```
Tier/Step 输出后
    ↓
【template_gate.py】 ← "马夫的鞭子"（L1即时检查）
    检查: 模板合规 + 执行纪律 + 禁止项 + audit_complete
    PASS → 继续下一Tier/Step
    FAIL → 返回具体错误，重做该部分（阻塞）
    ↓
Stage 报告完成后
    ↓
【quality_gates/qX_gate.py】 ← "阶段门控"（L2过程检查）
    检查: 章节存在性/内容完整性/逻辑链
    PASS → Stage完成
    FAIL → 整份报告重做（阻塞）
    ↓
全部Stage完成后
    ↓
【pre_delivery_checklist.py】 ← "交付前总检"（L3交付检查）
    检查: JSON产物 + DisciplineChecker + 工作流纪律 + L1L2L3验证
    PASS → 允许交付
    FAIL → 禁止交付（阻塞）
    ↓
git commit
    ↓
【post-commit hook】 ← "提交后审计"（L4记录检查）
    记录审计结果到 data/progress/post_commit_audits/
    不阻塞，仅记录
```

| 层级 | 脚本 | 检查内容 | 触发时机 | 失败处理 | 阻塞性 |
|------|------|---------|---------|---------|--------|
| L1 即时检查 | `template_gate.py` | 模板合规+执行纪律+禁止项+audit_complete | **每Tier/Step输出后** | 重做该Tier/Step | **阻塞** |
| L2 阶段门控 | `quality_gates/q{1-5}_gate.py` | 过程质量（章节存在性/内容完整性/逻辑链） | 各Stage报告完成后 | 整份报告重做 | **阻塞** |
| L3 交付总检 | `pre_delivery_checklist.py` | JSON产物+DisciplineChecker+工作流纪律+L1L2L3验证 | 最终交付前 | 禁止交付 | **阻塞** |
| L4 提交审计 | `post-commit hook` | API Key泄露/内容过少/完整审计 | git commit后 | 记录日志 | 不阻塞 |

### 8.2 template_gate.py 详细规范

**调用方式**: Orchestrator 在检测到当前 Tier/Step 输出完成后，通过 `subprocess.run` 调用：

```python
# Orchestrator 中的调用逻辑
import subprocess
import json

def run_template_gate(report_path: str, template_type: str, stage: str) -> dict:
    result = subprocess.run(
        ["python", "tools/template_gate.py", report_path, 
         "--template", template_type, "--stage", stage, "--json"],
        capture_output=True, text=True, timeout=60
    )
    output = json.loads(result.stdout)
    # output: {"status": "PASS|FAIL|WARN", "errors": [...], "warnings": [...]}
    return output
```

**错误反馈机制**:
1. template_gate 返回 FAIL 时，将 `output["errors"]` 写入 `data/feedback/gate_fail_{stage}_tier{N}.json`
2. Orchestrator 读取该文件，将错误列表格式化为文本，注入到当前上下文（占用 feedback_buffer 预算）
3. LLM 根据错误列表**针对性修正**（保留已通过部分）
4. 修正后重新运行 template_gate

**检查维度（5类）**:

| 维度 | 检查内容 | 检查方法 |
|------|---------|---------|
| **执行纪律** | 联网查询、多轮复核、分部输出、反向审核 | 文本搜索：`SearchWeb`调用标记、`sequentialthinking`步骤标记、红队标记 |
| **强制章节** | 模板要求的Tier/Step是否都存在 | 正则匹配章节标题 |
| **必要元素** | 假设锚定表、敏感性矩阵、三级买入价 | 正则/关键词匹配 |
| **禁止项** | "详见前文"替代完整数据、赔率无公式链 | 正则黑名单匹配 |
| **完成承诺** | `<audit_complete>` 标记 | 文本搜索 |

**返回码**:

| 返回码 | 含义 | 动作 |
|--------|------|------|
| 0 | PASS | 继续下一部分 |
| 1 | FAIL | **必须重做**，错误详情已写入 feedback 文件 |
| 2 | WARNING | 建议改进，不阻塞，但记录到 RALPH |

### 8.3 阶段门控脚本清单

| 脚本 | 版本 | 改造原则 | max_score |
|------|------|---------|----------|
| `q1_macro_gate.py` | V2.1 | 移除计数型检查，新增执行纪律检查 | — |
| `q2_sector_gate.py` | V3.0 | 移除数量阈值，保留联网证据/分部输出/红队 | — |
| `q3_stock_gate.py` | V3.0 | 移除候选池数量，保留Step结构/联网/复核 | — |
| `q4_review_gate.py` | V2.3 | 保留五道门控/Fresh Context检查 | 18 |
| `q5_backtest_gate.py` | V2.2 | 保留Tier结构/执行纪律 | 14 |

**共同改造原则**:
- ❌ 移除所有计数型数据正确性检查（数量/阈值/覆盖率）
- ✅ 保留过程质量检查（章节存在性/内容完整性/逻辑链）
- ✅ 新增执行纪律检查（联网/多轮复核/分部输出/红队/Fresh Context）

---

## 九、各 Stage 详细流程

> **通用规则**（适用于 Q1-Q5 全部 Stage）：
> 1. 每 Tier/Step 输出后，Orchestrator 自动调用 `template_gate.py`
> 2. FAIL 则读取 `data/feedback/gate_fail_*.json`，将错误注入上下文，LLM 针对性修正
> 3. PASS 则更新 RALPH.json，继续下一步
> 4. 全部 Tier/Step 完成后，调用 `quality_gates/qX_gate.py` 进行阶段门控
> 5. 阶段门控 PASS 后，调用 `extract_outputs.py` 提取 JSON 产物

### 9.1 Q1 宏观方向 — 8 步生成（含审计）

> 注：v1.0 标题写"7步"，实际表格8行。v2.0 标题修正为"8步"，与表格严格对应。

| 步骤 | 生成内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Tier 1 数据基座** | 6个维度全部包含；每个维度≥100字；数据表格≥6个 | 6/6维度完整 | 补充缺失维度 |
| 2 | **Tier 2 五维框架** | 5个框架全部包含；历史类比≥2个场景+共性/差异；V4六步流程+单因子表格 | 5/5框架完整 | 补充缺失框架 |
| 3 | **Tier 3 V5.1审计** | 假设锚定表≥5个；敏感性分析≥4个因子+结论翻转阈值；红队≥3条+具体逻辑；`<audit_complete>` | 4/4章节完整 | 补充缺失章节 |
| 4 | **Tier 4.1 指数方向预判** | 4指数×2期限×5方法=40组+TrendStrength+VolState+概率分布全部完成 | 全部完成 | 补充缺失计算 |
| 5 | **Tier 4.2 仓位建议** | 宏观评级→仓位系数映射表；A轨/B轨/现金比例 | 完整映射表 | 补充 |
| 6 | **Tier 4.3 对冲工具** | 具体对冲工具+对冲仓位计算公式 | 完整 | 补充 |
| 7 | **Q1整体门控** | `q1_macro_gate.py` V2.1 | 全部PASS | 根据FAIL项回退到对应Tier重做 |
| 8 | **执行证据块** | 联网搜索次数/sequentialthinking步骤/门控结果/数据合规声明 | 有且完整 | 补充 |

**Q1禁止项清单**（触发任一 = 该Tier重做）：
- ❌ 用"宏观数据详见前文"或"参考昨日报告"替代完整数据基座
- ❌ 五维框架融合分析中任一框架缺失
- ❌ 历史类比只有结论没有共性/差异分析
- ❌ V4宏观因子只有结论没有六步流程
- ❌ 敏感性分析只有表格没有结论翻转阈值
- ❌ 红队理由只有一句话没有具体逻辑
- ❌ 支撑/压力只用"我觉得"或"大概"，无计算过程
- ❌ 5种计算方法未全量执行（至少缺2种及以上）
- ❌ MacroScore未计算或未展示8个因子的输入数据
- ❌ 概率分布未与MacroScore和TrendStrength关联
- ❌ TrendStrength未计算或未展示ADX+MACD+RSI过程
- ❌ VolState未判定或未展示布林带宽度比值
- ❌ 概率分布公式链不完整（缺失η→σ→P_up计算过程）
- ❌ 11项参数冻结被篡改
- ❌ 数据口径错误（T日非当日/近期非近5日/年初至今vs单季同比混淆/主力净流入vs北向资金混淆）
- ❌ 术语错误（PE/PB/ROE/股息率）

**Q1质量门控检查清单**（最终交付前逐项勾选）：

| 检查项 | 最低标准 | 未达标动作 |
|--------|---------|-----------|
| 章节完整性 | Tier 1-4全部完成 | 缺失=拒绝 |
| Tier 1章节数 | 6/6（1.1-1.6） | 缺1个=拒绝 |
| Tier 2章节数 | 5/5（2.1-2.5） | 缺1个=拒绝 |
| Tier 3章节数 | 4/4（3.1-3.4） | 缺1个=拒绝 |
| Tier 4章节数 | 6/6（4.1+4.1++4.2+4.3+支撑压力+概率分布） | 缺1个=拒绝 |
| 数据表格数 | ≥6个 | <6个=警告 |
| 分析文字量 | 每个维度≥100字 | <100字=拒绝 |
| 执行证据块 | 有且完整 | 无=拒绝 |
| `<audit_complete>` | 有 | 无=拒绝 |

---

### 9.1+ Q1 审计轮次（轻量1轮）

> **触发条件**：Q1 生成完成后自动触发，不跳过。

| 步骤 | 审计内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Round 1 假设锚定与红队** | 关键假设来源核查（CPI/PPI/美联储利率/融资余额/美债收益率），标注L1/L2/L3验证等级；宏观因子敏感性分析验证；**≥3条看空理由** | 假设均有来源支撑+3条看空理由 | 补充缺失假设来源 |
| 2 | **五道门控（Q1简化版）** | Gate1搜索≥5次；Gate4年报/数据源≥2处；Gate5红队质疑≥3条 | 3/3门控通过 | 针对性修正失败门控 |
| 3 | **搜索日志表格** | 标准格式完整 | 完整表格 | 补充 |
| 4 | **关键发现分级** | 致命(>20%或方法论错误)/重大(5-20%或遗漏)/一般(<5%) | 已分类 | 补充 |
| 5 | **`<audit_complete>`** | 标记存在 | 必须有 | 补充 |

**Q1审计禁止项**：
- ❌ L1假设（记忆引用，无具体来源）未升级验证
- ❌ 敏感性分析只有结论没有结论翻转阈值
- ❌ 红队理由只有一句话没有具体逻辑
- ❌ 搜索日志格式不规范

---

### 9.2 Q2 板块分析 — 10 步生成（含审计）

> **模板选择**: Q2有两个模板。默认使用 `Q2_板块分析_标准模板.md`（完整版，8个强制章节，总行数≥300行）。当日时间紧张或数据不全时，可降级使用 `Q2_板块评分_标准模板.md`（精简版，4个Tier，总行数≥200行），但必须在执行证据中标注"使用精简版模板"。

| 步骤 | 生成内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Tier 1 宏观承接** | 当日市场核心数据；引用Q1结论；宏观对评分规则的影响 | 数据完整+引用Q1 | 补充数据 |
| 2 | **Tier 2 方法论** | 五维评分方法论完整；排除规则完整；启动天数定义完整；评分可复现性≥2个板块 | 4/4子项完整 | 补充缺失子项 |
| 3 | **Tier 3 板块数据采集** | 申万一级行业评分≥8个板块；申万二级≥4个；资金流向TOP5精确到亿元；横向一致性检查表格 | 评分完整+横向一致性通过 | 补充缺失板块/一致性检查 |
| 4 | **Tier 4 候选深度分析** | ≥2个候选板块；每板块含五维拆解+五套理论融合+供应链瓶颈猎手6步骤；持续性评估 | 候选分析完整 | 补充 |
| 5 | **Tier 4 排除简析** | ≥3个排除板块+排除原因 | 完整 | 补充 |
| 6 | **Tier 4 策略建议** | 排序表+仓位管理+结构选择+时间窗口+关键观察点≥5个 | 完整 | 补充 |
| 7 | **`<audit_complete>`** | 标记存在 | 必须有 | 补充 |
| 8 | **总行数检查** | 完整版≥300行 / 精简版≥200行 | 达标 | 扩充内容 |
| 9 | **执行证据块** | 并行Agent数/联网搜索次数/sequentialthinking步骤/门控结果/政策引用核查 | 有且完整 | 补充 |
| 10 | **Q2整体门控** | `q2_sector_gate.py` V3.0 | 全部PASS | 回退重做 |

**Q2禁止项清单**：
- ❌ 只写"市场情绪一般"等模糊描述，没有具体数字
- ❌ 不展示评分公式，直接给出综合分
- ❌ 不做横向一致性检查
- ❌ 启动天数不说明计算规则
- ❌ 用"参考Q1"替代当日市场核心数据
- ❌ 不引用Q1结论、不说明宏观对评分规则的影响
- ❌ 只评3个板块就结束（完整版≥8个一级板块）
- ❌ 候选板块深度分析缺少五套理论融合或供应链瓶颈猎手6步骤
- ❌ 数据口径错误
- ❌ 术语错误

**Q2质量门控检查清单**（完整版）：

| 检查项 | 最低标准 | 未达标动作 |
|--------|---------|-----------|
| 总行数 | ≥300行（精简版≥200行） | 自动拒绝 |
| 强制章节 | 8个全部 | 缺1个=拒绝 |
| 市场全景扫描 | 有具体数字，非模糊描述 | 拒绝 |
| 申万一级评分 | ≥8个板块 | 拒绝 |
| 候选深度分析 | ≥2个板块 | 拒绝 |
| 五套理论融合 | 每个候选板块5个理论全部 | 拒绝 |
| 供应链瓶颈猎手 | 每个候选板块6步骤全部 | 拒绝 |
| 排除板块 | ≥3个+排除原因 | 拒绝 |
| 策略建议 | 含仓位/结构/时间/观察点≥5个 | 拒绝 |
| 数据合规声明 | 完整 | 拒绝 |
| 执行证据块 | 有且完整 | 拒绝 |
| `<audit_complete>` | 有 | 拒绝 |

---

### 9.2+ Q2 审计轮次（轻量2轮）

| 步骤 | 审计内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Round 1 评分可复现性** | 抽查2-3个板块，独立复现五维评分公式 | 2-3个板块全部复现通过 | 修正不可复现部分 |
| 2 | **Round 2 横向一致性** | 评分公式/启动天数/催化剂评级/风险折扣是否跨板块一致；差异必须解释 | 一致性通过或差异已解释 | 修正不一致部分 |
| 3 | **五道门控（Q2简化版）** | Gate1搜索≥5次；Gate2计算复现差异<0.1%；Gate3横向一致性 | 3/3门控通过 | 针对性修正 |
| 4 | **搜索日志表格** | 标准格式完整 | 完整 | 补充 |
| 5 | **关键发现分级** | 致命/重大/一般 | 已分类 | 补充 |
| 6 | **`<audit_complete>`** | 标记存在 | 必须有 | 补充 |

**Q2审计禁止项**：
- ❌ 不展示评分公式，直接给出综合分
- ❌ 不做横向一致性检查
- ❌ 跨板块标准不一致且无解释
- ❌ 计算复现差异>0.1%

---

### 9.3 Q3 个股筛选 — 15 步生成（含审计）

| 步骤 | 生成内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Step 0 候选池** | 业务分部完整性检查；完整BOM四层结构；瓶颈识别表格；四要素筛选表格；Serenity八大缺陷扫描 | BOM完整+四要素筛选+缺陷扫描通过 | 补充BOM或缺陷说明 |
| 2 | **Step 1 故事筛选** | A轨/B轨区分；已知表现排除表格 | 双轨区分 | 补充 |
| 3 | **Step 2 行业周期** | 需求端/供给端/竞争格局/政策支持四维度 | 4/4维度完整 | 补充 |
| 4 | **Step 3 财报深读** | 商业模式评级(★★★★)；产业链位置识别；上下游话语权分析；护城河识别5类型表格；虚拟工厂测试（中游必做）；成本优势来源分类；商业模式评分100分制表格；财报验证与商业模式假设关联；现金流印钞机检查 | 评级完整+虚拟工厂通过+印钞机通过 | 补充缺失项 |
| 5 | **Step 4 故事量化** | 四维度星级评定 | 完整 | 补充 |
| 6 | **Step 5 利润预测** | 1年/3年/5年利润+完整算式；利润重复计算检查（5项）；双轨制估值（PE必做+DCF产能变化>30%时强制启用）；治理折价率修正（触发时） | 算式完整+重复计算通过 | 补充算式/检查 |
| 7 | **Step 5.1 量化交易价格** | 仅recommendation="买入"的标的强制输出；三级买入价；双线止损；分阶段止盈；赔率计算完整公式链；敏感性矩阵3×3；价格四要素与投资框架衔接声明 | 交易体系完整+价格体系衔接 | 补充（此Step缺失率最高） |
| 8 | **Step 6 硬性门槛** | PE(0,80)/PB(0.5,10)/负债率<70%/涨幅分层/累涨<15%/启动天数<6天 | 全部通过 | 剔除不合格标的 |
| 9 | **Step 7 综合评分** | 综合评分表含细则；F1-F6治理评分（触发时）；重点推荐≥2个标的+交易要素完整卡 | 评分完整 | 补充 |
| 10 | **Step 8 策略总结** | 明日操作框架；分仓建仓计划（具体价格触发+建仓比例）；关键观察点≥5个 | 完整 | 补充 |
| 11 | **Step 9 数据合规** | 数据合规声明；L1自洽检查执行；L2搜索验证执行；L3浏览器终审执行；L1/L2/L3验证级别标注 | 完整 | 补充 |
| 12 | **`<audit_complete>`** | 标记存在 | 必须有 | 补充 |
| 13 | **总行数检查** | ≥400行 | 达标 | 扩充内容 |
| 14 | **执行证据块** | 并行Agent数/联网搜索/sequentialthinking/门控结果/DCF估值/利润重复计算检查/Step5.1/F1-F6/天眼查L3 | 有且完整 | 补充 |
| 15 | **Q3整体门控** | `q3_stock_gate.py` V3.0 | 全部PASS | 回退到对应Step重做 |

**Q3禁止项清单**：
- ❌ 跳过商业模式评级直接分析财报
- ❌ 只给"靠什么赚钱"不给上下游话语权分析
- ❌ 中游企业不做虚拟工厂测试
- ❌ 评级与护城河识别不匹配
- ❌ 财报验证不关联商业模式假设
- ❌ 利润预测没有展示完整算式、没有核心假设说明
- ❌ 产能变化>30%时仅用PE倍数法，未做DCF
- ❌ 存在治理风险时未应用折价率修正
- ❌ 未进行利润重复计算检查
- ❌ 只写"赔率1:1.2"一句话，不展示完整算式链
- ❌ 缺少三级买入价或止损价
- ❌ 缺少分阶段止盈目标位
- ❌ 敏感性分析矩阵不完整
- ❌ 触发治理评分但未启用F1-F6评分
- ❌ F1-F6评分无事实依据
- ❌ 未使用天眼查/企查查等工具进行L3核查
- ❌ 治理评分与目标价修正脱节
- ❌ 未识别产业链位置
- ❌ 未明确成本优势来源分类
- ❌ 现金流印钞机检查未通过
- ❌ 使用供应链瓶颈猎手时未检查Serenity八大缺陷
- ❌ 数据口径错误
- ❌ 价格四要素与投资框架未衔接

**Q3质量门控检查清单**：

| 检查项 | 最低标准 | 未达标动作 |
|--------|---------|-----------|
| 总行数 | ≥400行 | 拒绝 |
| 强制章节 | Step 0-9全部 | 拒绝 |
| 执行证据块 | 有且完整 | 拒绝 |
| `<audit_complete>` | 有 | 拒绝 |
| Step 0 | 业务分部完整性；BOM完整；四要素筛选 | 缺=拒绝 |
| Step 1 | A轨/B轨区分 | 缺=拒绝 |
| Step 2 | 行业周期4维度完整 | 缺=拒绝 |
| Step 3 | ≥3核心候选财报深读；每只候选有"求"等级；上下游一句话总结；中游虚拟工厂通过；商业模式评分100分制完整；财报验证关联商业模式 | 缺=拒绝 |
| Step 4 | 故事可持续性4维度 | 缺=拒绝 |
| Step 5 | 1/3/5年利润+完整算式；利润重复计算5项通过；PE必做；DCF产能变化>30%时强制；治理折价触发时执行 | 缺=拒绝 |
| Step 5.1 | 买入标的：三级买入价+双线止损+分阶段止盈+赔率公式链+敏感性矩阵3×3+估值参数表+交易要素卡+分仓建仓 | 缺=拒绝 |
| Step 6 | PE/PB/负债率/涨幅分层/累涨/启动天数全部复核 | 缺=拒绝 |
| Step 7 | 综合评分表含细则；所有标的完成治理快速扫描；触发标的完成F1-F6+信息核查工具表；重点推荐≥2个；排除标的列表 | 缺=拒绝 |
| Step 8 | 明日操作框架+介入条件+仓位建议+关键观察点≥5个 | 缺=拒绝 |
| Step 9 | 数据合规声明+L1/L2/L3验证级别标注 | 缺=拒绝 |

---

### 9.3+ Q3 审计轮次（中量3轮，条件触发升级5轮）

| 步骤 | 审计内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Round 1 基础数据核查** | 逐标的核查五维（产量/价格/成本/权益比例/PE估值）；计算逻辑展示完整算式；标注单位一致性、税态一致性；识别虚构项目 | 5维全部核查通过 | 补充缺失核查 |
| 2 | **Round 2 交叉验证** | A/B轨标准一致性检查；同板块横向对比；跨时间假设一致性；利润预测横向合理性 | 一致性通过或已标记"选择性执法" | 修正不一致部分 |
| 3 | **Round 3 计算终审** | 强制独立复现利润预测（不参考原文算式，差异>5%标记为计算错误）；目标价/赔率计算复现；Python自动化验算 | 复现差异<5%；升级评估完成 | 修正计算错误；升级时进入Round 4-5 |
| 4 | **五道门控（Q3完整版）** | Gate1搜索≥8次/标的；Gate2计算复现差异<0.1%；Gate3横向一致性；Gate4年报引用≥1处/标的；Gate5红队质疑≥3条 | 5/5通过 | 针对性修正 |
| 5 | **搜索日志表格** | 标准格式完整 | 完整 | 补充 |
| 6 | **关键发现分级** | 致命(>20%)/重大(5-20%)/一般(<5%) | 已分类 | 补充 |
| 7 | **`<audit_complete>`** | 标记存在 | 必须有 | 补充 |

**Q3审计升级触发条件**：
- Round 1-3 累计计算错误 > 2 处 → **自动升级为5轮完整审计**
- 升级后执行：Round 4 Fresh Context反向审计 + Round 5 Python整合验证

**Q3审计禁止项**：
- ❌ 价格/成本税态未标注（含税/不含税）
- ❌ 单位不一致未标记
- ❌ 远期产能未标记
- ❌ 计算复现差异>0.1%
- ❌ 利润预测无完整算式
- ❌ 选择性执法未标记

---

### 9.4 Q4 风险审核 — 15 步生成（含审计）

| 步骤 | 生成内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Stage 1 硬性淘汰** | H1 ST/*ST / H2 近5日跌停 / H3 负面新闻 / H4 主力连续走弱 / H5 治理风险（触发时）检查表格 | 5/5检查完整（触发时） | 补充缺失检查 |
| 2 | **模块一 事实锚定** | 关键事实×来源×可信度L1/L2/L3 | 完整 | 补充 |
| 3 | **模块二 因果链审计** | 上涨逻辑链+最脆弱环节标注 | 完整 | 补充 |
| 4 | **模块三 情景建模** | 乐观/基准/悲观三情景×概率/净利润/市值 | 3/3情景完整 | 补充 |
| 5 | **模块四 红队对抗** | ≥3条反驳理由，每条含具体逻辑 | ≥3条 | 补充 |
| 6 | **模块五 决策矩阵** | 5维度量化评分+阈值 | 完整 | 补充 |
| 7 | **模块六 商业模式脆弱性** | 评级复核/虚拟工厂复验/护城河衰减/定价权侵蚀/≥3个风险点 | 完整 | 补充 |
| 8 | **模块七 治理结构红队** | F1-F6因子核查/治理折价率评估/4条治理反驳（触发时） | 完整 | 补充 |
| 9 | **模块八 估值仓位量化** | 估值复核/赔率复核/仓位量化调整/假设破坏检测≥3条/标的 | 完整 | 补充 |
| 10 | **Stage 3 五道门控** | Gate1搜索≥8次/标的；Gate2计算复现差异<0.1%；Gate3横向一致性；Gate4年报引用≥2处；Gate5红队质疑≥3条 | 5/5通过 | 补充未通过的门控 |
| 11 | **Stage 4 独立审计轮（原Fresh Context）** | 当前对话中切换审计员角色，仅接收最小上下文，四项任务（独立基本面/计算复现/选择性执法/颠覆性错误） | 完成独立终审 | 不通过则报告不能交付 |
| 12 | **Stage 5 Python整合验证** | 自动化六步：①读取Round 1-4输出+RALPH.json ②全局计算验证 ③横向一致性最终扫描 ④发现等级汇总 ⑤版本演进对比 ⑥生成统一报告 | 6步全部完成 | 补充缺失步骤 |
| 13 | **审核结论** | 审核结论表格；风险警告≥3条（含⚠️标注）；`<audit_complete>` | 完整 | 补充 |
| 14 | **执行证据块** | 并行Agent数/联网搜索/sequentialthinking/门控结果/H5治理风险核查/天眼查L3核查/计算复现≥2只/独立审计轮结果/Stage5整合验证结果 | 有且完整 | 补充 |
| 15 | **Q4整体门控** | `q4_review_gate.py` V2.3 | 全部PASS | 回退重做 |

**关于 Step 11 "Stage 4 独立审计轮"的说明**：
- Q4 模板原文将 Fresh Context 称为 "Stage 4"，为避免与**架构 Stage 4**（stock_reviewer）混淆，v2.0 将其改名为 **"Q4-Stage 4 独立审计轮"**
- 实现方式：当前对话中切换为 `fresh_context_auditor` 角色，刻意不参考前面的分析推理过程，仅基于原始数据和事实进行质疑
- 如果审计员角色仍受前面分析影响，可要求用户开启新的浏览器标签页/新会话来执行此步骤

**Q4禁止项清单**：
- ❌ Stage 1缺失任一检查项（H1-H5）
- ❌ 红队对抗少于3条
- ❌ 情景建模只有基准没有乐观/悲观
- ❌ 事实锚定没有可信度标注
- ❌ 决策矩阵综合评分直接给数字没有分项
- ❌ 模块六缺失（商业模式脆弱性审计）
- ❌ 模块六中未复核Q3给出的商业模式评级
- ❌ 模块七缺失（触发治理评分时）
- ❌ H5治理风险未核查（触发时）
- ❌ 被淘汰股票出现在推荐中
- ❌ 数据缺失时未标注"数据缺失，需人工确认"
- ❌ 催化剂不明时编造催化剂
- ❌ Gate 3或Gate 5质量判断未做诚实声明
- ❌ Stage 5 Python整合验证缺失或未执行
- ❌ 计算复现差异>0.1%
- ❌ 数据口径错误/术语错误

**Q4质量门控检查清单**：

| 检查项 | 最低标准 | 未达标动作 |
|--------|---------|-----------|
| 章节完整性 | Tier 1-3全部完成 | 拒绝 |
| Stage 1检查项 | 4/4（触发治理时5/5） | 拒绝 |
| Stage 2模块 | 6/6（模块六必做） | 拒绝 |
| Stage 3五道门控 | 5/5通过 | 暂停，补充后重审 |
| Stage 4 独立审计轮 | 完成独立终审 | 不通过=报告不能交付 |
| 红队反驳 | ≥3条 | 拒绝 |
| 情景数 | ≥3个 | 拒绝 |
| 商业模式风险点 | ≥3条 | 拒绝 |
| 虚拟工厂复验 | 中游企业必做 | 拒绝 |
| 红队对抗完成度 | 所有通过标的必须完成 | 拒绝 |
| 数据缺失标注 | 数据缺失时必须标注 | 默认通过=拒绝 |
| 催化剂不明 | 必须保留"催化剂不明"，不得编造 | 编造=拒绝 |
| 淘汰规则执行 | 被淘汰股票不得出现在推荐中 | 拒绝 |
| 模块八完整性 | 估值复核+赔率复核+仓位调整+假设破坏≥3条/标的 | 拒绝 |
| 执行证据块 | 有且完整 | 拒绝 |
| `<audit_complete>` | 有 | 拒绝 |

---

### 9.5 Q5 回测验证 — 13 步生成（含审计）

| 步骤 | 生成内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Tier 1 当日回顾** | Q1-Q4摘要表；当日最终操作建议 | 完整 | 补充 |
| 2 | **Tier 2 历史修正追踪** | 历史Q5修正追踪表；延期≥2次的修正标注urgency升级 | 完整+升级标注 | 补充 |
| 3 | **Tier 3 系统性偏差** | 偏差现象描述；根因≥2条；偏差性质判定 | 完整 | 补充 |
| 4 | **Tier 4 修正优化** | 修正建议总览表；JSON格式修正建议；最小证伪条件；修正优先级与实施路径 | 完整 | 补充 |
| 5 | **Tier 5 合格判断** | 各模块评估表；关键判断≥3条 | 完整 | 补充 |
| 6 | **Tier 6 事后审视** | 每只推荐股审视表 | 完整 | 补充 |
| 7 | **Tier 7 数据溯源** | 数据溯源表；原则遵守声明 | 完整 | 补充 |
| 8 | **Tier 8 待确认事项** | 待确认事项表；确认方式说明 | 完整 | 补充 |
| 9 | **Tier 9 事件日历** | ≥3个未来关键事件 | ≥3个 | 补充 |
| 10 | **总行数检查** | ≥250行 | ≥250 | 扩充内容 |
| 11 | **`<audit_complete>`** | 标记存在 | 必须有 | 补充 |
| 12 | **执行证据块** | 并行Agent数/联网搜索/sequentialthinking/门控结果/回测数据完整性/偏差归因 | 有且完整 | 补充 |
| 13 | **Q5整体门控** | `q5_backtest_gate.py` V2.2 | 全部PASS | 回退重做 |

**Q5禁止项清单**：
- ❌ 产物只有JSON没有Markdown报告（Q5报告必须是Markdown格式）
- ❌ 缺少历史修正建议追踪
- ❌ 新增系统性偏差只有结论没有根因分析
- ❌ 修正建议没有最小证伪条件
- ❌ 合格判断凭直觉没有数据支撑
- ❌ 基于单日结果做长期结论
- ❌ 样本不足时强行修正（应标注"待积累样本"）
- ❌ 产出<250行
- ❌ 数据口径错误/术语错误

**Q5质量门控检查清单**：

| 检查项 | 最低标准 | 未达标动作 |
|--------|---------|-----------|
| 总行数 | ≥250行 | 拒绝 |
| Tier 1 | 2/2 | 拒绝 |
| Tier 2 | 2/2 | 拒绝 |
| Tier 3 | 3/3（或明确写"无新偏差"） | 拒绝 |
| Tier 4 | 4/4 | 拒绝 |
| Tier 5 | 2/2 | 拒绝 |
| Tier 6 | 1/1（或明确写"无推荐"） | 拒绝 |
| Tier 7 | 2/2 | 拒绝 |
| Tier 8 | 2/2 | 拒绝 |
| Tier 9 | 1/1（≥3个未来关键事件） | 拒绝 |
| 修正建议数 | ≥1条（样本不足写"待积累样本"） | 拒绝 |
| 历史修正追踪 | 至少追踪上1次Q5的修正 | 拒绝 |
| 执行证据块 | 有且完整 | 拒绝 |
| `<audit_complete>` | 有 | 拒绝 |

---

### 9.6 级联一致性检查（跨阶段）

每阶段完成后，Orchestrator 自动执行：

| 检查项 | 触发条件 | 检查内容 | 失败处理 |
|--------|---------|---------|---------|
| Q1→Q2 | Q2开始前 | Q2不得自行上调position_coefficient；必须引用Q1结论 | Q2重做 |
| Q2→Q3 | Q3开始前 | Q3候选池必须包含Q2推荐的tier3_candidates；不得推荐Q2 excluded_sectors中的板块 | 调整候选池 |
| Q3→Q4 | Q4开始前 | Q4必须根据valuation_model_source选择审核路径 | 按路径执行 |
| Q3→S3.5 | S3.5开始前 | 推荐标的列表非空 | 跳过S3.5 |
| S4→S4.5 | S4.5开始前 | Q4审核通过的标的列表非空 | 跳过S4.5 |
| S4.5→S5 | S5开始前 | S4.5发现的颠覆性错误已处理或标记 | 触发用户介入点2 |
| Q4→Q5 | Q5开始前 | Q5必须核对Q1-Q4全部输出 | 补充缺失阶段 |
| 跨报告数值 | 每阶段后 | 目标价容差<5%、止损价容差<5%、仓位系数容差<0.02 | 修正偏差 |
| RALPH状态 | 每阶段后 | 检查RALPH.json是否存在且已更新该Stage状态 | 补充更新 |
| 时间戳 | 每阶段后 | data_baseline_date是否与报告日期一致 | 不一致则标注时效性声明 |
| 知识库版本锁定 | 每阶段后 | 引用的知识库文档版本是否与模板要求一致 | 不一致则升级或标注降级 |

**知识库版本锁定检查清单**：

| 知识库文档 | 版本要求 | 检查点 |
|-----------|---------|--------|
| `质量优先执行纪律_v2.0.md` | v2.0, 2026-05-21生效 | Q1-Q5全部 |
| `五维执行框架_v5.2_终极版.md` | v5.2 | Q1五维框架/Q2五套理论 |
| `宏观风险与支撑压力计算模型_v1.0.md` | v1.0 | Q1支撑压力计算 |
| `商业模式评级体系_v1.0.md` | v1.0 | Q3商业模式评级/Q4模块六 |
| `公司治理结构风险权重因子体系_v1.0.md` | v1.0, 2026-05-19生效 | Q3 F1-F6/Q4 H5+模块七 |
| `factor_mining_system_review_v4_formula_guide.md` | v4 | Q1 V4宏观因子 |

---

### 9.7 异常处理与 Ralph 自纠正循环

**核心原则**: 审核失败 → 将失败原因精确反馈给LLM → LLM针对性修正失败部分 → 重新生成 → 重跑门控。

#### Ralph Loop 迭代机制

| 层级 | 上限 | 说明 |
|------|------|------|
| **单Agent单任务** | max_iterations = 5 | 单Agent单轮最多5次自纠正 |
| **单轮总计** | per_round_total = 20 | 一轮所有Agent迭代总和上限 |
| **全局硬上限** | global_total = 80 | 整个复核流程绝对上限 |
| **强制反思** | reflect_every = 2 | 每2次迭代，Agent必须输出反思日志 |

**迭代策略**:
- Iteration 1: 全面工作
- Iteration 2-4: **针对性修正**Gate失败部分，保留已通过部分
- Iteration 5: 最后一次机会，若仍无法通过 → **明确标记"需要用户介入"**

**Reflect Every 强制反思清单**（每2次迭代触发）:
1. 我是否陷入了先入为主？
2. 我是否忽略了官方数据源（年报/公告）？
3. 我是否与其他标的/板块横向对比了？
4. 我是否过于精确？（定量结论是否掩盖不确定性？）

#### 异常处理规则

| 异常场景 | 处理流程 |
|---------|---------|
| template_gate / 审计门控 FAIL | 返回精确错误列表（具体到章节/字段/数值）→ 写入feedback文件 → Orchestrator读取并注入上下文 → LLM针对性修正 → 重新生成 → 重新运行门控 → 迭代计数++ → 若<max_iterations则继续，否则标记"需用户介入" |
| 单Agent达max_iterations(5次) | 暂停该Agent，标记`status: "need_user_intervention"`，RALPH.json记录失败原因 |
| 单轮达per_round_total(20次) | 暂停该轮审计，触发用户介入点1 |
| 全局达global_total(80次) | 硬停止，标记任务失败，触发降级方案 |
| 连续3次FAIL（同一代理同一部分） | 标记为"质量不合格"，启动降级方案（使用上一交易日结论+当日关键更新） |
| 上游产物缺失 | 下游暂停执行，等待上游重新产出 |
| 数据源不可用 | 重试3次 → 降级数据源（L3→L2→L1）→ 标注降级 |
| P0级错误（数值异常/年份错误/无source_url） | 阻止发布，必须修正 |
| 上下文即将溢出 | 触发compaction：当前产物写入文件 → 清除工作区 → 加载摘要继续 |
| 会话中断 | 下次启动时读取checkpoint，从断点继续 |

#### 用户介入点（3个）

| 介入点 | 触发条件 | 决策选项 |
|--------|---------|---------|
| **介入点1** | 单Agent达5次 或 单轮达20次 | [a]继续迭代 [b]接受当前结果（降级发布） [c]人工修正后继续 |
| **介入点2** | Q4独立审计轮/Round 3(Q3升级后)发现颠覆性错误 | [a]接受反向审计结论 [b]启动额外验证轮次 [c]返回上一轮重新核查 [d]标记为"争议项" |
| **介入点3** | 最终审计完成后 | [a]发布 [b]补充分析 [c]退回核查 [d]标记争议 |

---

### 9.8 交付前总检清单

全部Q1-Q5完成后，Orchestrator 自动运行 `pre_delivery_checklist.py`：

| 检查项 | 通过标准 |
|--------|---------|
| JSON产物完整性 | Q1-Q5全部产物存在且可解析（Pydantic校验通过） |
| 执行证据块 | 每阶段都有完整的execution_evidence |
| `<audit_complete>` | 每份报告都有完成承诺标记 |
| 跨报告一致性 | 数值容差在允许范围内 |
| 时间戳合规 | data_baseline_date与报告日期一致或有时效性声明 |
| 来源分级 | 关键数据L3单来源可接受，L2建议双来源，L1禁止作为唯一来源 |
| 门控结果 | Q1-Q5各自门控全部PASS |
| L1-L2-L3验证执行 | 关键数据已完成L1自洽检查；L1存疑或高风险数据已完成L2搜索验证；L1与L2差异>5%或涨幅>10%已完成L3浏览器终审 | 未执行则拒绝 |
| RALPH.json完整性 | `data/ralph/{DATE}_RALPH.json`存在，含production状态+audit状态+known_limitations | 缺失则拒绝 |
| 参数冻结合规 | 宏观计算11项参数未被篡改 | 篡改则拒绝 |
| 总行数 | Q1/Q2/Q3/Q4/Q5均满足最低行数要求 |
| 产物版本 | 全部产物为 `_final` 版本（非中间重试版本） |

---

### 9.9 会话启动自检清单（执行任何Q1-Q5前必须完成）

Orchestrator 在接收用户指令后，首先执行以下自检：

| 自检项 | 检查内容 | 未通过动作 |
|--------|---------|-----------|
| 时间确认 | 当前日期/交易日确认；数据基线日期T日确认 | 停止执行 |
| 数据新鲜度 | T日数据是否可获取；若T-1数据需标注"数据延迟" | 标注延迟 |
| 术语精确性 | PE=市盈率/PB=市净率/ROE=净资产收益率/股息率=分红/市值 | 术语校准 |
| 数据源验证 | 当前可用数据源列表（L1/L2/L3）；不可用的标注降级 | 降级处理 |
| 前置依赖 | 上一交易日产物是否存在；回测修正参数是否已读取 | 补充或降级 |
| 防偷懒指令 | 明确声明：禁止省略步骤/禁止用"详见前文"替代/禁止编造数据 | 写入RALPH.json |
| 上下文预算 | 当前上下文使用量是否在安全范围内 | 若接近上限先compaction |
| checkpoint | 是否存在同日期未完成的checkpoint | 存在则询问用户：继续/重新开始 |

---


## 十、RALPH 状态管理中心

### 10.1 设计原则（解决 v1.0 Markdown 更新难题）

v1.0 使用 `RALPH.md` 作为状态中心，但 Markdown 没有标准 AST 解析器，程序无法可靠地更新嵌套结构。

**v2.0 双轨制**：
- **`data/ralph/{DATE}_RALPH.json`**：机器主存储，JSON格式，Orchestrator/Python脚本直接读写
- **`data/ralph/{DATE}_RALPH.md`**：人类可读视图，由 `ralph/renderer.py` 从 JSON 自动渲染生成

### 10.2 RALPH.json Schema

```python
# agent_runtime/ralph/state_manager.py

from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from datetime import datetime
from enum import Enum

class StageName(str, Enum):
    S1_MACRO = "s1_macro"
    S2_SECTOR = "s2_sector"
    S3_STOCK = "s3_stock"
    S3_5_CALC = "s3_5_calc"
    S4_REVIEW = "s4_review"
    S4_5_FRESH = "s4_5_fresh"
    S5_BACKTEST = "s5_backtest"
    S6_REPORT = "s6_report"

class StageStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    GATE_FAIL = "gate_fail"
    NEED_RETRY = "need_retry"
    NEED_USER = "need_user_intervention"
    DONE = "done"
    SKIPPED = "skipped"

class GateResult(BaseModel):
    gate_name: str
    passed: bool
    score: Optional[float] = None
    max_score: Optional[int] = None
    errors: List[str] = []
    warnings: List[str] = []
    timestamp: str

class StageRecord(BaseModel):
    stage: StageName
    status: StageStatus
    iteration_count: int = 0  # 当前Stage迭代次数
    products: List[str] = []  # 产物路径列表
    gate_results: List[GateResult] = []
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    duration_seconds: Optional[float] = None

class RalphState(BaseModel):
    """RALPH.json 根模型"""
    date: str = Field(..., pattern=r"\d{4}-\d{2}-\d{2}")
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    
    # 生产状态
    production: Dict[str, StageRecord] = Field(
        default_factory=dict,
        description="各Stage生产状态"
    )
    
    # 全局审计
    global_audit: dict = Field(
        default_factory=lambda: {
            "gate1_search_count": 0,
            "gate1_status": "pending",
            "gate2_calc_diff_pct": None,
            "gate2_status": "pending",
            "gate3_consistency_status": "pending",
            "gate4_annual_citations": 0,
            "gate4_status": "pending",
            "gate5_redteam_count": 0,
            "gate5_status": "pending",
            "fresh_context_conflicts": 0,
            "fresh_context_status": "pending"
        }
    )
    
    # 已知限制
    known_limitations: List[dict] = Field(default_factory=list)
    
    # 全局状态
    global_status: str = Field(default="in_progress")  # in_progress/done/failed
    global_audit_complete: bool = Field(default=False)
    
    # 统计
    total_iterations: int = 0
    total_gate_runs: int = 0
    total_gate_fails: int = 0
    
    # 介入记录
    user_interventions: List[dict] = Field(default_factory=list)
    
    # 降级标记
    degraded_mode: bool = Field(default=False)
    degradation_reason: Optional[str] = None

class RalphStateManager:
    """RALPH状态管理器"""
    
    def __init__(self, date_str: str, data_dir: str = "data/ralph"):
        self.date_str = date_str
        self.json_path = f"{data_dir}/{date_str}_RALPH.json"
        self.md_path = f"{data_dir}/{date_str}_RALPH.md"
        self.state = self._load_or_create()
    
    def _load_or_create(self) -> RalphState:
        """加载已有状态或创建新状态"""
        pass
    
    def update_stage(self, stage: StageName, **kwargs):
        """更新指定Stage的状态"""
        pass
    
    def add_gate_result(self, stage: StageName, gate_result: GateResult):
        """添加门控结果"""
        pass
    
    def add_limitation(self, category: str, description: str, severity: str):
        """添加已知限制"""
        pass
    
    def mark_degraded(self, reason: str):
        """标记降级模式"""
        pass
    
    def save(self):
        """保存JSON + 重新渲染MD"""
        # 1. 写入 JSON
        # 2. 调用 renderer.py 生成 MD
        pass
```

### 10.3 RALPH.md 渲染模板

```markdown
# RALPH 状态报告 — {{date}}

> 生成时间: {{updated_at}}
> 全局状态: {{global_status}}
> 降级模式: {{degraded_mode}}

## 一、生产状态

| Stage | 状态 | 迭代 | 产物 | 耗时 | 门控结果 |
|-------|------|------|------|------|---------|
{% for stage in stages %}
| {{stage.name}} | {{stage.status}} | {{stage.iteration_count}} | {{stage.products|join(", ")}} | {{stage.duration}}s | {{stage.gate_summary}} |
{% endfor %}

## 二、全局审计

| 门控 | 状态 | 指标 |
|------|------|------|
| Gate1 搜索 | {{global_audit.gate1_status}} | 搜索次数: {{global_audit.gate1_search_count}} |
| Gate2 计算 | {{global_audit.gate2_status}} | 差异: {{global_audit.gate2_calc_diff_pct}}% |
| Gate3 一致性 | {{global_audit.gate3_consistency_status}} | — |
| Gate4 年报引用 | {{global_audit.gate4_status}} | 引用数: {{global_audit.gate4_annual_citations}} |
| Gate5 红队 | {{global_audit.gate5_status}} | 反驳数: {{global_audit.gate5_redteam_count}} |
| Fresh Context | {{global_audit.fresh_context_status}} | 冲突数: {{global_audit.fresh_context_conflicts}} |

## 三、已知限制

{% for limitation in known_limitations %}
- [{{limitation.severity}}] {{limitation.category}}: {{limitation.description}}
{% endfor %}

## 四、用户介入记录

{% for intervention in user_interventions %}
- [{{intervention.time}}] 介入点{{intervention.point}}: {{intervention.decision}}
{% endfor %}

---
全局审计完成: {{global_audit_complete}}
```

---

## 十一、回测修正闭环

### 11.1 触发机制（解决 v1.0 "自动触发"模糊问题）

| 触发方式 | 实现 | 使用场景 |
|---------|------|---------|
| **手动触发** | 用户输入 "执行回测修正"，Orchestrator 检测到指令后进入 Stage 5 | 主要方式，可控 |
| **调度触发** | `tools/auto_scheduler.py` 支持 cron 模式，次日收盘后检查是否需要触发 | 辅助方式，需系统支持 |
| **Orchestrator 自动触发** | Stage 6 报告完成后，Orchestrator 记录待回测标记；下次会话启动时若检测到待回测且已过收盘时间，提示用户 | 提醒方式 |

### 11.2 核心服务

`agent_runtime/services/backtest_service.py`：

| 功能 | 产物路径 | 说明 |
|------|---------|------|
| 每日快照评估 | `data/backtest/results/daily_analysis/{DATE}.json` | 评估前日推荐表现 |
| 推荐跟踪状态机 | `data/backtest/results/daily_feedback/recommendation_tracking.json` | 跟踪所有active推荐 |
| 修正参数生成 | `data/backtest/results/daily_feedback/feedback_adjustments.json` | 生成可调参数 |
| 失败归因记录 | `data/backtest/results/daily_feedback/prediction_failures.jsonl` | 结构化日志 |

### 11.3 推荐跟踪状态机

```python
# agent_runtime/services/backtest_service.py

from enum import Enum

class RecommendationStatus(str, Enum):
    ACTIVE = "active"           # 持续观察
    HIT_TARGET = "hit_target"   # 达到目标价 → 成功，评分1.0
    STOP_LOSS = "stop_loss"     # 触发止损 → 失败，记录归因
    TIMEOUT = "timeout"         # 超过20个交易日 → 超时关闭
    MANUAL_CLOSE = "manual"     # 用户手动关闭 → 记录原因

class RecommendationTracker:
    """推荐跟踪器"""
    
    def __init__(self, tracking_file: str):
        self.tracking_file = tracking_file
        self.active_recommendations = self._load()
    
    def add_recommendation(self, stock_code: str, entry_price: float,
                          target_price: float, stop_loss: float,
                          recommendation_date: str):
        """添加新推荐"""
        pass
    
    def evaluate_snapshot(self, date_str: str, market_data: dict):
        """每日收盘后评估所有active推荐"""
        # 检查是否 hit_target / stop_loss / timeout
        # 更新状态，生成修正建议
        pass
    
    def generate_adjustments(self) -> dict:
        """生成修正参数"""
        pass
```

### 11.4 修正参数自动生效

```python
# data/backtest/results/daily_feedback/feedback_adjustments.json

{
    "generated_at": "2026-05-23T15:30:00+08:00",
    "based_on_date": "2026-05-22",
    "adjustments": {
        "bias_position_scale": {
            "bullish": 1.0,
            "neutral": 1.0,
            "bearish": 0.8
        },
        "emotion_position_cap": {
            "hot": 0.55,
            "overheat": 0.35,
            "ebb": 0.25
        },
        "sector_score_threshold_delta": 0.0,
        "stock_pick_pe_tolerance_delta": 0.0
    },
    "adjustment_reasons": [
        {
            "parameter": "bias_position_scale.bearish",
            "old_value": 1.0,
            "new_value": 0.8,
            "reason": "连续3日偏空信号准确，降低偏空场景仓位以控制风险"
        }
    ]
}
```

**自动生效流程**：
1. Stage 5 生成 `feedback_adjustments.json`
2. 下一日 Stage 1 开始前，Orchestrator 读取该文件
3. 将修正参数注入到宏观分析师的系统提示词上下文中
4. 各 Stage 的 Service 在初始化时读取并应用相关参数

---

## 十二、会话恢复机制（新增）

### 12.1 断点保存

每个 Stage 完成（状态变为 DONE 或 GATE_FAIL）后，Orchestrator 自动保存 checkpoint：

```python
# agent_runtime/daily_commander/checkpoint.py

import json
from datetime import datetime

class Checkpoint:
    """断点状态"""
    
    def save(self, date_str: str, stage: PipelineStage, status: StageStatus,
             ralph_state_path: str, products_dir: str):
        checkpoint = {
            "date": date_str,
            "stage": stage.value,
            "status": status.value,
            "ralph_state_path": ralph_state_path,
            "products_dir": products_dir,
            "saved_at": datetime.now().isoformat(),
            "context_digest": self._generate_context_digest(),
            "next_action": self._determine_next_action(stage, status)
        }
        path = f"data/checkpoint/{date_str}_checkpoint.json"
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(checkpoint, f, ensure_ascii=False, indent=2)
    
    def load(self, date_str: str) -> dict:
        path = f"data/checkpoint/{date_str}_checkpoint.json"
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            return None
    
    def _determine_next_action(self, stage, status) -> str:
        """根据断点状态确定下一步动作"""
        if status == StageStatus.DONE:
            return f"进入下一阶段: {stage.next().name}"
        elif status == StageStatus.GATE_FAIL:
            return f"重试当前阶段: {stage.name}"
        elif status == StageStatus.NEED_USER:
            return "等待用户介入"
        return "未知状态，需人工检查"
```

### 12.2 恢复流程

```
用户: "分析今日行情"
    ↓
Orchestrator: 检查 data/checkpoint/{DATE}_checkpoint.json
    ↓
存在且未完成？
    ├── 是 → 提示用户："检测到未完成的分析（断点：Stage X，状态：Y）"
    │         用户选项：[继续] [重新开始] [查看状态]
    │         [继续] → 读取RALPH.json → 从断点Stage继续
    │         [重新开始] → 删除checkpoint → 从头开始
    │         [查看状态] → 显示RALPH.md摘要
    └── 否 → 正常从头开始
```

### 12.3 异常恢复场景

| 场景 | 检测方式 | 恢复动作 |
|------|---------|---------|
| 网络中断 | 下次会话启动时检测到未完成checkpoint | 提示用户继续 |
| Kimi CLI超时 | 同上 | 提示用户继续 |
| 用户主动停止 | 同上 | 提示用户继续 |
| 系统崩溃 | 同上 | 提示用户继续 |
| 产物文件损坏 | RALPH.json记录与文件系统不一致 | 从上一个完好Stage重做 |
| RALPH.json损坏 | 校验失败 | 从checkpoint重建或从头开始 |

---

## 十三、实现路线图

### Phase 1: 基础设施（第1-2周）

| 任务 | 产物 | 优先级 |
|------|------|--------|
| 创建项目目录结构 | `mkdir` 全部目录 | P0 |
| 创建 `.env.example` 和 `.gitignore` | 安全规范落地 | P0 |
| 实现 `RalphState` + `RalphStateManager` | `agent_runtime/ralph/` | P0 |
| 实现 `ContextManager` | `agent_runtime/daily_commander/context_manager.py` | P0 |
| 实现 `Checkpoint` | `agent_runtime/daily_commander/checkpoint.py` | P0 |
| 定义全部 Pydantic Schema | `agent_runtime/schemas/*.py` | P0 |
| 实现 `template_gate.py` 框架 | `tools/template_gate.py` | P0 |
| 实现 `extract_outputs.py` 框架 | `tools/extract_outputs.py` | P1 |
| 编写 pytest 测试框架 | `tests/` | P1 |

### Phase 2: 核心流水线（第3-4周）

| 任务 | 产物 | 依赖 |
|------|------|------|
| 实现 `Orchestrator` 状态机 + 调度逻辑 | `agent_runtime/daily_commander/orchestrator.py` | Phase 1 |
| 实现 `entry.py` CLI入口 | `agent_runtime/daily_commander/entry.py` | Phase 1 |
| 实现 Stage 1 Service (`macro_service.py`) | 宏观分析流水线 | Phase 1 |
| 实现 Stage 2 Service (`sector_service.py`) | 板块分析流水线 | Phase 1 |
| 实现 `incremental_pipeline.py` | 通用增量生成框架 | Phase 1 |
| 实现 Q1 Gate (`q1_macro_gate.py`) | Q1质量门控 | Phase 1 |
| 实现 Q2 Gate (`q2_sector_gate.py`) | Q2质量门控 | Phase 1 |
| 编写 Q1-Q2 集成测试 | `tests/test_q1_q2_pipeline.py` | Phase 2 |

### Phase 3: 个股与审核（第5-6周）

| 任务 | 产物 | 依赖 |
|------|------|------|
| 实现 Stage 3 Service (`stock_service.py`) | 个股筛选流水线 | Phase 2 |
| 实现 Stage 3.5 Service (`calc_verify_service.py`) | 计算验算 | Phase 2 |
| 实现 Stage 4 Service (`review_service.py`) | 风险审核流水线 | Phase 2 |
| 实现 Stage 4.5 Service (`fresh_context_service.py`) | 反向审计 | Phase 2 |
| 实现 Q3 Gate (`q3_stock_gate.py`) | Q3质量门控 | Phase 2 |
| 实现 Q4 Gate (`q4_review_gate.py`) | Q4质量门控 | Phase 2 |
| 实现 `pre_delivery_checklist.py` | 交付前总检 | Phase 2 |
| 编写 Q3-Q4 集成测试 | `tests/test_q3_q4_pipeline.py` | Phase 3 |

### Phase 4: 回测与整合（第7周）

| 任务 | 产物 | 依赖 |
|------|------|------|
| 实现 Stage 5 Service (`backtest_service.py`) | 回测修正闭环 | Phase 3 |
| 实现 Stage 6 Service (report整合) | 报告生成 | Phase 3 |
| 实现 `auto_scheduler.py` | 调度辅助 | Phase 3 |
| 实现 Q5 Gate (`q5_backtest_gate.py`) | Q5质量门控 | Phase 3 |
| 编写完整端到端测试 | `tests/test_end_to_end.py` | Phase 4 |

### Phase 5: 优化与文档（第8周）

| 任务 | 产物 |
|------|------|
| 性能优化（上下文管理、文件IO） | 优化后的运行时 |
| 完善错误处理与降级方案 | 健壮性增强 |
| 编写完整操作手册 | `README.md` |
| 代码审查与重构 | 清理代码 |
| 验收测试 | 全部测试通过 |

---

## 十四、核心代码框架

### 14.1 Orchestrator 核心类

```python
# agent_runtime/daily_commander/orchestrator.py

class StockAIOrchestrator:
    """StockAI 总指挥编排器"""
    
    def __init__(self, date_str: str, config: dict):
        self.date_str = date_str
        self.config = config
        self.ralph = RalphStateManager(date_str)
        self.context = ContextManager(config.get("context_budget", CONTEXT_BUDGET))
        self.checkpoint = Checkpoint()
        self.current_stage = PipelineStage.IDLE
        
        # 服务注册表
        self.services = {
            PipelineStage.S1_MACRO: MacroService(),
            PipelineStage.S2_SECTOR: SectorService(),
            PipelineStage.S3_STOCK: StockService(),
            PipelineStage.S3_5_CALC: CalcVerifyService(),
            PipelineStage.S4_REVIEW: ReviewService(),
            PipelineStage.S4_5_FRESH: FreshContextService(),
            PipelineStage.S5_BACKTEST: BacktestService(),
            PipelineStage.S6_REPORT: ReportService(),
        }
    
    def run(self) -> dict:
        """主入口：执行完整流水线"""
        # 1. 会话启动自检
        if not self._session_startup_check():
            return {"status": "aborted", "reason": "startup_check_failed"}
        
        # 2. 检查断点
        checkpoint = self.checkpoint.load(self.date_str)
        if checkpoint and checkpoint["status"] != StageStatus.DONE.value:
            action = self._prompt_user_for_checkpoint(checkpoint)
            if action == "resume":
                self.current_stage = PipelineStage(checkpoint["stage"])
            elif action == "restart":
                self._clean_previous_run()
        
        # 3. 执行流水线
        for stage in self._stage_sequence(start_from=self.current_stage):
            result = self._execute_stage(stage)
            if result["status"] == "need_user":
                return self._trigger_user_intervention(stage, result)
            if result["status"] == "failed" and result["degraded"]:
                return self._run_degraded_mode()
        
        # 4. 交付前总检
        if not self._pre_delivery_check():
            return {"status": "delivery_rejected"}
        
        # 5. 生成最终报告
        return self._generate_final_report()
    
    def _execute_stage(self, stage: PipelineStage) -> dict:
        """执行单个Stage"""
        # 1. 上游检查
        self._require_upstream(stage)
        
        # 2. 加载上游摘要
        upstream_digest = self.context.load_upstream_digest(stage, self.date_str)
        
        # 3. 调用Service生成
        service = self.services[stage]
        self.ralph.update_stage(stage, status=StageStatus.IN_PROGRESS)
        
        report_md, product_json = service.run(
            date_str=self.date_str,
            upstream_digest=upstream_digest,
            context_budget=self.context.get_remaining()
        )
        
        # 4. template_gate检查
        gate_result = self._run_template_gate(stage, report_md)
        if gate_result["status"] == "FAIL":
            return self._handle_gate_fail(stage, gate_result)
        
        # 5. 阶段门控
        stage_gate_result = self._run_stage_gate(stage, report_md)
        if not stage_gate_result["passed"]:
            return self._handle_stage_gate_fail(stage, stage_gate_result)
        
        # 6. 提取产物
        self._extract_product(stage, report_md, product_json)
        
        # 7. 更新RALPH + 保存checkpoint
        self.ralph.update_stage(stage, status=StageStatus.DONE)
        self.checkpoint.save(self.date_str, stage, StageStatus.DONE, ...)
        
        return {"status": "success"}
    
    def _handle_gate_fail(self, stage: PipelineStage, gate_result: dict) -> dict:
        """处理template_gate失败"""
        iteration = self.ralph.state.production[stage.value].iteration_count
        if iteration >= MAX_ITERATIONS:
            return {"status": "need_user", "reason": "max_iterations_reached"}
        
        # 写入feedback
        self._write_gate_feedback(stage, gate_result)
        
        # 更新RALPH
        self.ralph.update_stage(stage, status=StageStatus.GATE_FAIL)
        self.ralph.add_gate_result(stage, GateResult(...))
        
        # 返回给调用者，调用者将决定重试或暂停
        return {"status": "retry", "errors": gate_result["errors"]}
    
    def _run_degraded_mode(self) -> dict:
        """降级模式：使用上一交易日结论"""
        prev_date = self._get_previous_trading_day(self.date_str)
        prev_products = self._load_previous_products(prev_date)
        
        # 生成降级报告
        degraded_report = self._generate_degraded_report(prev_products)
        
        self.ralph.mark_degraded(f"使用{prev_date}结论降级发布")
        
        return {
            "status": "degraded_success",
            "report": degraded_report,
            "based_on": prev_date
        }
```

### 14.2 Service 基类

```python
# agent_runtime/services/base.py

from abc import ABC, abstractmethod

class BaseStageService(ABC):
    """Stage Service 基类"""
    
    @property
    @abstractmethod
    def stage_name(self) -> str:
        pass
    
    @property
    @abstractmethod
    def template_path(self) -> str:
        pass
    
    @abstractmethod
    def run(self, date_str: str, upstream_digest: str, 
            context_budget: int, **kwargs) -> tuple[str, dict]:
        """
        执行Stage，返回 (Markdown报告, JSON产物)
        
        Args:
            date_str: 分析日期
            upstream_digest: 上游产物摘要
            context_budget: 可用上下文预算
            
        Returns:
            (report_md, product_json)
        """
        pass
    
    def load_template(self) -> str:
        """加载模板文件"""
        with open(self.template_path, 'r', encoding='utf-8') as f:
            return f.read()
    
    def save_product(self, date_str: str, product: dict):
        """保存产物到文件"""
        pass
```

---

## 十五、安全规范

### 15.1 API Key 管理

| 要求 | 实现 |
|------|------|
| 不硬编码 | 所有 API Key 从环境变量读取 |
| 不提交git | `.env` 已加入 `.gitignore` |
| 模板文件 | `.env.example` 提供模板，不含真实Key |
| 运行时检查 | `entry.py` 启动时检查必需环境变量，缺失则报错退出 |

```python
# entry.py 启动检查
import os
from dotenv import load_dotenv

load_dotenv()

REQUIRED_ENVS = ["TUSHARE_TOKEN"]
OPTIONAL_ENVS = ["KIMI_API_KEY"]

def check_environment():
    missing = [e for e in REQUIRED_ENVS if not os.getenv(e)]
    if missing:
        raise EnvironmentError(f"缺少必需环境变量: {missing}")
```

### 15.2 产物数据安全

| 数据类型 | 处理方式 |
|---------|---------|
| 交易计划（持仓建议） | 产物文件标注保密级别：【内部】 |
| API Key | 绝不出现在任何产物中（template_gate检查项） |
| 用户身份信息 | 不收集、不存储 |
| 日志中的敏感数据 | 日志脱敏处理（股票代码保留，持仓金额模糊化） |

### 15.3 Git 安全

```gitignore
# .gitignore
.env
__pycache__/
*.pyc
data/products/
data/ralph/
data/checkpoint/
data/feedback/
reports/
backtest/results/
*.log
```

---

## 十六、附录

### A. 核心文件清单（实现版）

| 文件 | 预估行数 | 作用 | 实现优先级 |
|------|---------|------|-----------|
| `agent_runtime/daily_commander/orchestrator.py` | 500+ | 八阶段状态机 + 调度逻辑 | P0 |
| `agent_runtime/daily_commander/context_manager.py` | 300+ | 上下文预算管理 | P0 |
| `agent_runtime/daily_commander/checkpoint.py` | 150+ | 断点保存/恢复 | P0 |
| `agent_runtime/daily_commander/entry.py` | 200+ | CLI入口 | P1 |
| `agent_runtime/ralph/state_manager.py` | 300+ | RALPH.json读写 | P0 |
| `agent_runtime/ralph/renderer.py` | 150+ | JSON→MD渲染 | P1 |
| `agent_runtime/schemas/*.py` (7个文件) | 各100+ | Pydantic产物模型 | P0 |
| `agent_runtime/services/base.py` | 50+ | Service基类 | P0 |
| `agent_runtime/services/macro_service.py` | 400+ | Stage 1业务逻辑 | P1 |
| `agent_runtime/services/sector_service.py` | 400+ | Stage 2业务逻辑 | P1 |
| `agent_runtime/services/stock_service.py` | 600+ | Stage 3业务逻辑 | P2 |
| `agent_runtime/services/calc_verify_service.py` | 200+ | Stage 3.5业务逻辑 | P2 |
| `agent_runtime/services/review_service.py` | 500+ | Stage 4业务逻辑 | P2 |
| `agent_runtime/services/fresh_context_service.py` | 200+ | Stage 4.5业务逻辑 | P2 |
| `agent_runtime/services/backtest_service.py` | 400+ | Stage 5业务逻辑 | P3 |
| `tools/template_gate.py` | 500+ | 模板门控 | P0 |
| `tools/extract_outputs.py` | 300+ | Markdown→JSON提取 | P1 |
| `tools/incremental_pipeline.py` | 200+ | 增量生成框架 | P1 |
| `tools/auto_scheduler.py` | 150+ | 调度辅助 | P3 |
| `审计/quality_gates/q1_macro_gate.py` | 200+ | Q1门控 | P1 |
| `审计/quality_gates/q2_sector_gate.py` | 200+ | Q2门控 | P1 |
| `审计/quality_gates/q3_stock_gate.py` | 250+ | Q3门控 | P2 |
| `审计/quality_gates/q4_review_gate.py` | 250+ | Q4门控 | P2 |
| `审计/quality_gates/q5_backtest_gate.py` | 200+ | Q5门控 | P3 |
| `审计/pre_delivery_checklist.py` | 300+ | 交付前总检 | P2 |

### B. 与 v1.0 变更对照表

| 变更项 | v1.0 | v2.0 | 原因 |
|--------|------|------|------|
| Stage编号 | 1,2,3,3.5,4,4.5,5,6（小数点） | 1,2,3,3.5,4,4.5,5,6（保留但明确命名） | 命名冲突已通过在Q4模板中改名解决 |
| Q4模板内Stage 4 | 称为"Stage 4 Fresh Context" | 称为"Q4-Stage 4 独立审计轮" | 避免与架构Stage 4混淆 |
| RALPH存储 | `RALPH.md` 直接读写 | `RALPH.json` 主存储 + `RALPH.md` 渲染 | Markdown无法可靠程序更新 |
| 上下文管理 | "全程保留完整上下文" | 预算分配 + 按需加载 + compaction | 256K不够，需现实策略 |
| Agent配置 | `.kimi/agents/*.yaml` 激活 | `.kimi/agents/` 仅作Prompt模板备份 | 防止Kimi CLI误启动独立进程 |
| Q1步骤数 | 标题"7步"实际8行 | 标题"8步"对应8行 | 一致性 |
| Q2步骤数 | 标题"9步"实际10行 | 标题"10步"对应10行 | 一致性 |
| Q3步骤数 | 标题"13步"实际15行 | 标题"15步"对应15行 | 一致性 |
| Q4步骤数 | 标题"13步"实际15行 | 标题"15步"对应15行 | 一致性 |
| Q5步骤数 | 标题"12步"实际13行 | 标题"13步"对应13行 | 一致性 |
| `calc_verifier.py` | 已删除但功能仍被引用 | 功能分配到 Stage 3.5 Service 和 Q3 Round 3 | 明确替代方案 |
| 断点恢复 | 无 | 新增checkpoint机制 | 应对会话中断 |
| 产物版本 | 无版本控制 | `_v1/_v2/_final` 版本管理 | 支持重试回溯 |
| 实现路线图 | 无 | Phase 1-5 详细计划 | 使AI可逐步生成 |
| 核心代码框架 | 无 | Orchestrator/Service基类伪代码 | 使AI生成一致代码结构 |

### C. 术语表

| 术语 | 定义 |
|------|------|
| **Stage** | 流水线中的一个主要阶段（如宏观分析、板块分析） |
| **Tier** | 报告中的顶层章节（如Q1 Tier 1 数据基座） |
| **Step** | 报告中的具体步骤（如Q3 Step 5 利润预测） |
| **template_gate** | 即时模板合规检查（"马夫的鞭子"） |
| **quality_gate** | 阶段完成后门控检查 |
| **RALPH** | 跨Agent状态中心（五维框架核心） |
| **Fresh Context** | 反向审计，刻意不参考前序分析 |
| **L1/L2/L3** | 数据验证三级：L1自洽/L2搜索/L3浏览器 |
| **产物(product)** | 机器可读的JSON结构化输出 |
| **报告(report)** | 人类可读的Markdown分析文档 |
| **降级模式** | 使用上一交易日结论的fallback方案 |
| **compaction** | 上下文压缩，释放tokens |

---

> **架构方案 v2.0 完成。本方案已解决 v1.0 中发现的25项问题，补充了目录结构、技术栈、实现路线图、核心代码框架、上下文管理策略、断点恢复机制、安全规范等关键内容，可作为AI逐步生成实现的权威蓝图。**
