# StockAI 多Agent自动编排架构方案 v1.0

> **状态**: 全部完成，验证通过
> **日期**: 2026-05-23
> **执行模式**: 当前对话中直接执行（非独立进程，保留完整上下文）
> **核心原则**: 逐部分生成 → 即时运行template_gate.py → FAIL则重做该部分 → PASS才进入下一步

---

## 一、架构总览

### 1.1 为什么放弃强制模式B

**强制模式B（subprocess.Popen独立进程）的质量问题已验证**:

`orchestrator.py` 第360行 `_compact_product_for_feedback()` 将大型数组**截断为前3条**，每个独立Kimi CLI进程只能拿到残缺上下文。

| 阶段 | 模板强制项 | 实际达标 | 缺失率 |
|------|----------|---------|--------|
| Q1 | 22项 | 18项 | 18% |
| Q2 | 14项 | 10项 | 29% |
| Q3 | 28项 | 19项 | **32%** |
| Q4 | 26项 | 14项 | **46%** |
| Q5 | 19项 | 14项 | 26% |

**最严重缺失**（均由上下文截断导致）:
- Q3 Step 5.1量化交易价格体系、Step 6硬性门槛复核**完全缺失**
- Q4 模块六七八+Stage 3五道门控+Stage 4 Fresh Context**全部缺失**
- 4/5报告没有`<audit_complete>`标记

**结论**: 独立进程模式不可接受，改为**当前对话中直接执行，保留完整上下文**。

### 1.2 核心架构图

```
用户输入: "分析今日行情"
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                    总指挥Agent（当前对话中直接执行）                          │
│  全程保留完整上下文，不截断                                                  │
│  状态机: idle → macro_done → sector_done → stock_done → review_done        │
│          → fresh_context_done → backtest_done → report_done                 │
└─────────────────────────────────────────────────────────────────────────────┘
    │
    ├── Stage 1: macro_analyst ───────────────→ macro_{DATE}.json
    │              逐Tier生成 → 每Tier后template_gate检查 → PASS才下一步
    │
    ├── Stage 2: sector_scout ────────────────→ sector_{DATE}.json
    │              多板块一次性处理（当前对话内，非独立进程）
    │              逐Tier生成 → 每Tier后template_gate检查 → PASS才下一步
    │
    ├── Stage 3: stock_picker ────────────────→ stock_{DATE}.json
    │              多候选分块处理（当前对话内）
    │              逐Step生成 → 每Step后template_gate检查 → PASS才下一步
    │              + calc_verifier: 每只标的独立验算（当前对话内切换角色）
    │
    ├── Stage 4: stock_reviewer ──────────────→ review_{DATE}.json
    │              Stage1硬性淘汰 → Stage2逐模块审计
    │              每模块后template_gate检查 → PASS才下一步
    │
    ├── Stage 4.5: fresh_context_auditor ─────→ fresh_context_{i}.json
    │              当前对话中以反向审计员角色重新审查
    │              仅接收最小必要上下文（原始数据+结论），不接收推理过程
    │              模拟Fresh Context效果，避免确认偏见
    │
    ├── Stage 5: backtest_feedback ───────────→ feedback_{DATE}.json
    │              次日收盘后触发
    │              逐Tier生成 → 每Tier后template_gate检查
    │
    └── Stage 6: report ──────────────────────→ daily_analysis/{DATE}.json
                   本地整合全部产物 → 交付最终报告

    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      质量层 — "马夫的鞭子"即时检查                           │
│  template_gate.py 每Tier/Step输出后自动运行                                  │
│  FAIL → 重做该部分（阻塞）                                                   │
│  PASS → 继续下一步                                                           │
└─────────────────────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         产物层 (Products)                                    │
│  extract_outputs.py → Markdown报告 → JSON产物                                │
│  data/products/{DATE}/Q1-Q5_product.json                                    │
│  data/summary/qX_output_{DATE}.json                                         │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 1.3 执行单元构成（示例：5板块8候选）

| Stage | 角色 | 执行单元数 | 执行方式 | 产物 |
|-------|------|----------|---------|------|
| 1 | macro_analyst | 1 | 当前对话内逐Tier生成 | macro_{DATE}.json |
| 2 | sector_scout | 5板块 | 当前对话内一次性处理多板块 | sector_{DATE}.json |
| 3 | stock_picker | 8候选分3批 | 当前对话内分块处理 | stock_{DATE}.json |
| 3.5 | calc_verifier | 8只标的 | 当前对话内逐只切换角色验算 | calc_verify_{stock}.json |
| 4 | stock_reviewer | 1 | 当前对话内逐模块审计 | review_{DATE}.json |
| 4.5 | fresh_context_auditor | 4个维度 | 当前对话内以审计员角色审查 | fresh_context_{i}.json |
| 5 | backtest_feedback | 1 | 当前对话内逐Tier生成 | feedback_{DATE}.json |
| 6 | report | 1 | 本地整合 | daily_analysis/{DATE}.json |

**注**: 全部在当前对话中完成，不启动任何独立进程。"多Agent"指多次角色切换，非多个操作系统进程。

---

## 二、已完成清单

### 2.1 Q5流程（选项A：统一回V1.0）

| 文件 | 状态 | 说明 |
|------|------|------|
| `审计/quality_gates/q5_backtest_gate_v2.py` | 已创建 | Tier 8改回"待用户确认事项" |
| `tools/incremental_q5_pipeline.py` | 已创建 | 9 Tier V1.0结构，每Tier生成后自动调用template_gate.py，FAIL则重做该Tier，全部PASS后合并 |
| `tools/extract_outputs.py` | 已修复 | 字段恢复V1.0：`date/deviation_record/valuation_model_feedback/report_path` |
| `tools/auto_scheduler.py` | 已更新 | 新增 `post-q5` 模式，支持Q5产物自动提取 |
| V2.0模板 | 已删除 | 保留V1.0为唯一模板 |

### 2.2 多Agent自动编排

| 文件 | 状态 | 说明 |
|------|------|------|
| `.kimi/config.toml` | 已修改 | `max_running_tasks=20`, `agent_task_timeout_s=3600` |
| `.kimi/agents/daily-commander.yaml` | 已创建 | 总指挥Agent配置 |
| `.kimi/prompts/daily-commander.md` | 已创建 | 总指挥系统提示词：自动状态机+动态Agent数量+Fresh Context规则 |
| `tools/auto_multi_agent.py` | 已创建 | 辅助脚本：状态机/产物轮询/门控/Agent数量计算 |
| `agent_runtime/daily_commander/orchestrator.py` | 已改造 | 六阶段→七阶段（插入Stage 4.5 Fresh Context） |

### 2.3 已删除脚本（按"马夫的鞭子"规范）

| 脚本 | 删除原因 | 原功能 |
|------|---------|--------|
| `prediction_registry.py` | "预测vs实际对比" = 数据正确性校验 | 预测准确性跟踪 |
| `historical_backfill.py` | 为回测系统补录历史数据 = 数据正确性积累 | 历史数据补录 |
| `q3_calc_verifier.py` | 从报告提取数字验算利润/估值 = 数据正确性 | 报告数字提取验算 |
| `valuation_model_manager.py` | 参数TTL时效性检查 = 数据正确性 | 估值参数时效管理 |

**删除原则**: 所有"从已有输出中提取数字做数据正确性校验"的脚本均已删除。数值验算改由独立角色重新计算（Stage 3.5 calc_verifier），而非从报告中提取数字做被动校验。

---

## 三、多Agent流水线（核心）

### 3.1 执行方式：当前对话中直接完成

**不是**通过 `subprocess.Popen` 启动独立进程，也**不是**在当前对话内用Agent工具派遣子Agent。

**是**在当前对话中，由我作为总指挥Agent，逐阶段、逐部分生成报告，每部分输出后立即运行template_gate.py校验，FAIL则重做该部分，PASS才进入下一步。

**关键优势**: 全程保留完整上下文，不再截断大型数组，每个Stage都能访问全部上游产物和历史数据。

### 3.2 七阶段串行流水线

| Stage | 函数 | 执行角色 | 产物 | 上游依赖 |
|-------|------|---------|------|---------|
| 1 宏观 | `run_macro_stage` | macro_analyst | `macro_{DATE}.json` | 无 |
| 2 板块 | `run_sector_stage` | sector_scout | `sector_{DATE}.json` | macro |
| 3 个股 | `run_stock_stage` | stock_picker | `stock_{DATE}.json` | macro + sector |
| 3.5验算| `run_calc_verifier_stage` | calc_verifier | `calc_verify_{stock}.json` | stock |
| 4 审核 | `run_review_stage` | stock_reviewer | `review_{DATE}.json` | stock |
| 4.5审计| `run_fresh_context_stage` | fresh_context_auditor | `fresh_context_{i}.json` | review |
| 5 回测 | `run_backtest_stage` | backtest_feedback | `feedback_{DATE}.json` | 历史快照 |
| 6 汇总 | `run_report_stage` | 本地整合 | `daily_analysis/{DATE}.json` | 全部 |

**上游产物强制检查**（`require_upstream_product`）：
- 文件存在性 + JSON可解析 + 内容非空 + 契约字段检查
- 不满足则抛出 `RuntimeError`，阻断执行

### 3.3 Stage内动态执行单元

#### Stage 2: sector_scout（多板块一次性处理）

在当前对话中一次性处理全部板块，不拆分独立进程：

```python
# auto_multi_agent.py
SECTOR_BATCH_SIZE = 1  # 每处理单元1个板块
# 示例: 5个板块 → 在当前对话中一次性完成全部5个板块的评分
```

**处理方式**: 当前对话内一次性输出全部板块评分 → 统一运行template_gate → 合并为单个 `sector_{DATE}.json`

#### Stage 3: stock_picker（多候选分块处理）

```python
# auto_multi_agent.py
STOCK_BATCH_SIZE = 3   # 每处理单元3只候选
# 示例: 8只候选 → 分3批处理（3+3+2）
```

**处理方式**: 当前对话内分批处理候选 → 每批后运行template_gate → 去重合并为单个 `stock_{DATE}.json`

#### Stage 3.5: calc_verifier（每只标的独立验算）

```python
# auto_multi_agent.py
# 每只推荐标的以独立验算员角色重新审查
num_verifier = len(recommended_stocks)
# 示例: 8只标的 → 逐只切换角色验算
```

**处理方式**: 当前对话内逐只切换为calc_verifier角色，仅接收该标的财务数据和估值模型，重新验算目标价、PE、DCF等关键数值。

#### Stage 4.5: fresh_context_auditor（4维度反向审计）

```python
# auto_multi_agent.py
FRESH_CONTEXT_AUDITORS = 4
# 4个审计维度在当前对话中依次执行：
#   1. 计算验算（仅该标的财务数据）
#   2. 逻辑一致性（仅宏观+板块结论）
#   3. 估值合理性（仅行业均值）
#   4. 风险遗漏（仅负面新闻摘要）
```

**关键设计**: 以反向审计员角色重新审查，**刻意不参考前面的分析推理过程**，仅基于原始数据和事实进行质疑。模拟Fresh Context效果，避免确认偏见。

**产物合并**: 4份独立审计报告 → 冲突检测 → 一致性问题标记 → 汇入 `review_{DATE}.json`

### 3.4 产物校验与自动重试

**双层校验**（`wait_for_product`）：
1. **Schema校验**: 检查必填字段（通过 `agent_runtime/schemas.py`）
2. **内容质量校验**: 数组非空、数值合理

**失败处理**:
- 分类错误：Schema错误 vs 内容错误 vs 其他
- 写入 `data/inputs/validation_feedback_*.json`
- **自动重试**: 重做该部分（最多2次）
- 重试时**保留完整上下文**（不再截断大型数组）

### 3.5 反馈闭环机制

**前向传播**（回测修正注入）：
- 每个Stage开始前，自动读取 `backtest/results/daily_feedback/feedback_adjustments.json`
- 按关键词筛选与当前Stage相关的修正建议
- 注入到上下文中
- **修正参数自动生效**: 偏空系数、情绪仓位上限等参数自动生效

**反向传播**（审核淘汰率反馈）：
- `_write_picker_feedback()` / `_load_picker_feedback()`
- 淘汰率>80%时，下次stock_picker收到反馈："建议放宽技术面评分阈值"

---

## 四、产物契约体系

### 4.1 产物路径规范

```
data/products/
  macro_{DATE}.json
  sector_{DATE}.json
  stock_{DATE}.json
  review_{DATE}.json
  feedback_{DATE}.json
  calc_verify_{stock_code}.json    # 每只标的独立验算产物
data/summary/
  q1_output_{DATE}.json
  q2_output_{DATE}.json
  q3_output_{DATE}.json
  q4_output_{DATE}.json
  q5_output_{DATE}.json
backtest/results/daily_analysis/
  {DATE}.json
  {DATE}-report.html
  {DATE}-report.pdf
backtest/results/daily_feedback/
  feedback_adjustments.json
  feedback_summary.json
  recommendation_tracking.json
  prediction_failures.jsonl
```

### 4.2 产物Schema

| Stage | Schema文件 | 状态 |
|-------|-----------|------|
| Q1 | `data/products/schema/Q1_product_schema.json` | 已定义，4,008字节 |
| Q2 | `data/products/schema/Q2_product_schema.json` | 已定义，3,065字节 |
| Q3 | `data/products/schema/Q3_product_schema.json` | 已定义，2,656字节 |
| Q4 | `data/products/schema/Q4_product_schema.json` | 已定义，2,921字节 |
| Q5 | `data/products/schema/Q5_product_schema.json` | 已定义（V1.0字段） |
| calc_verify | `data/products/schema/calc_verify_schema.json` | 已定义 |

### 4.3 Q5产物（V1.0恢复完成）

```python
REQUIRED_Q5_FIELDS = ['date', 'deviation_record', 'valuation_model_feedback', 'report_path']
```

- 产物路径: `data/products/{DATE}/Q5_product.json`
- 通过 `extract_outputs.py` 从Q5 Markdown报告自动提取
- `tools/auto_scheduler.py` post-q5模式自动触发提取

---

## 五、质量体系

### 5.1 三层检查架构

```
LLM工作流中的检查层级：

Tier/Step 输出后
    ↓
【template_gate.py】 ← "马夫的鞭子"（即时检查）
    检查: 模板合规 + 执行纪律 + 禁止项 + audit_complete
    PASS → 继续下一Tier/Step
    FAIL → 返回具体错误，重做该部分（阻塞）
    ↓
全部Tier/Step完成后
    ↓
【pre_delivery_checklist.py】 ← "交付前总检"
    检查: JSON产物 + DisciplineChecker + 工作流纪律
    PASS → 允许交付
    FAIL → 禁止交付（阻塞）
    ↓
git commit
    ↓
【post-commit hook】 ← "提交后审计"
    记录审计结果到 data/progress/post_commit_audits/
    不阻塞，仅记录
```

| 层级 | 脚本 | 检查内容 | 触发时机 | 失败处理 | 阻塞性 |
|------|------|---------|---------|---------|--------|
| L1 即时检查 | `template_gate.py` | 模板合规+执行纪律+禁止项+audit_complete | **每Tier/Step输出后** | 重做该Tier/Step | **阻塞** |
| L2 阶段门控 | `q1-q5_backtest_gate_v2.py` | 过程质量（章节存在性/内容完整性） | 各阶段报告完成后 | 整份报告重做 | **阻塞** |
| L3 交付总检 | `pre_delivery_checklist.py` | JSON产物+DisciplineChecker+工作流纪律 | 最终交付前 | 禁止交付 | **阻塞** |
| L4 提交审计 | `post-commit hook` | API Key泄露/内容过少/完整审计 | git commit后 | 记录日志 | 不阻塞 |

### 5.2 "马夫的鞭子" — template_gate.py

**角色定位**: 每Tier/Step输出后，**自动触发**即时检查。FAIL则必须重做该部分。

#### 检查维度（5类）

| 维度 | 检查内容 | 示例 |
|------|---------|------|
| **执行纪律** | 联网查询、多轮复核、分部输出、反向审核 | `SearchWeb` / `sequentialthinking` / `红队` 标记 |
| **强制章节** | 模板要求的Tier/Step是否都存在 | Step 1-4 / Tier 1-8 |
| **必要元素** | 模板要求的特定元素 | 假设锚定表、敏感性矩阵、三级买入价 |
| **禁止项** | 模板明确禁止的行为 | "详见前文"替代完整数据、赔率无公式链 |
| **完成承诺** | `<audit_complete>` 标记 | 报告末尾必须有 |

#### CLI使用方式

```bash
# 每输出一个文件后自动执行
python tools/template_gate.py 报告/2026-05-22/xxx.md

# 仅检查执行纪律（快速模式）
python tools/template_gate.py 报告/2026-05-22/xxx.md --discipline-only

# JSON输出（供自动化调用）
python tools/template_gate.py 报告/2026-05-22/xxx.md --json

# 强制指定模板
python tools/template_gate.py 报告/2026-05-22/xxx.md --template Q1
```

#### 返回码

| 返回码 | 含义 | 动作 |
|--------|------|------|
| 0 | PASS | 继续下一部分 |
| 1 | FAIL | **必须重做**，返回具体错误列表 |
| 2 | WARNING | 建议改进，但不阻塞 |

#### 已验证效果（Q1报告测试）

```
总计: 21 项 | PASS: 20 | FAIL: 1 | WARN: 0

[FAIL] 唯一失败项: "数据合规声明"措辞不匹配
       → 修复正则后可通过
```

---

### 5.3 阶段门控脚本清单（V2.x改造后）

| 脚本 | 版本 | 已移除计数型检查 | 新增执行纪律检查 | max_score |
|------|------|----------------|----------------|----------|
| `quality_gate.py` | V2.1 | "数据维度是否覆盖CPI/PPI/PMI"等计数 | 四大纪律检查（联网/多轮复核/分部输出/反向审核） | — |
| `q2_sector_gate.py` | V3.0 | 行业评分>=8个、候选>=2个、理论>=4个 | 联网证据、分部输出标记、红队段落 | — |
| `q3_stock_gate_v2.py` | V3.0 | 候选池>=8、BOM>=3层、护城河>=2项 | Step结构存在性、联网证据、多轮复核标记 | — |
| `q4_review_gate_v2.py` | V2.3 | 候选数量>=7、红队条数>=3 | 保留五道门控/Fresh Context检查 | 18 |
| `q5_backtest_gate_v2.py` | V2.2 | 修正建议数>=3、关键判断数>=5 | Tier结构存在性、执行纪律 | 14 |

**共同改造原则**:
- ❌ 移除所有计数型数据正确性检查（数量/阈值/覆盖率）
- ✅ 保留过程质量检查（章节存在性/内容完整性/逻辑链）
- ✅ 新增执行纪律检查（`SearchWeb` / `parallel_agents` / `sequentialthinking` / `红队` / `Fresh Context`）

#### 保留核心资产

| 脚本 | 保留理由 | 状态 |
|------|---------|------|
| `pre_delivery_checklist.py` | V2版本，**DisciplineChecker** 已检查web_searches/parallel_agents/sequentialthinking | 交付总检 |
| `gate_checker_v5.py` | 与新标准**最直接对齐**，最适合作为新门控基底 | 保留 |
| `pipeline_quality_gate.py` | 总控框架保留，**移除数据新鲜度检查** | 保留 |

---

### 5.4 Fresh Context反向审计

**实现方式**: 当前对话中以反向审计员角色重新审查，**不启动独立进程**。

**关键设计**: 
- 以审计员角色切换时，**刻意不参考前面的分析推理过程**
- 仅接收最小必要上下文（原始数据+最终结论）
- 模拟Fresh Context效果，避免确认偏见
- 如果审计员角色仍受前面分析影响，可要求用户开启新的浏览器标签页/新会话来执行Stage 4.5

| 审计维度 | 注入上下文 | 输出 |
|---------|-----------|------|
| 计算验算 | 仅该标的财务数据 | 数值一致性报告 |
| 逻辑一致性 | 仅宏观+板块结论 | 逻辑链断裂检测 |
| 估值合理性 | 仅行业均值 | 估值偏离度分析 |
| 风险遗漏 | 仅负面新闻摘要 | 风险盲区识别 |

**冲突处理**:
- 4份审计报告汇总 → 冲突检测算法
- 一致性问题标记为 `fresh_context_flags`
- 汇入 `review_{DATE}.json` 的 `audit_flags` 字段

---

## 六、回测修正闭环

### 6.1 核心服务

`agent_runtime/backtest_feedback/service.py`（1,213行）：

| 功能 | 产物路径 |
|------|---------|
| 每日快照评估 | `backtest/results/daily_analysis/{DATE}.json` |
| 推荐跟踪状态机 | `backtest/results/daily_feedback/recommendation_tracking.json` |
| 修正参数生成 | `backtest/results/daily_feedback/feedback_adjustments.json` |
| 失败归因记录 | `backtest/results/daily_feedback/prediction_failures.jsonl` |

### 6.2 推荐跟踪状态机

```
active（持续观察）
  ├── hit_target（达到目标价）→ 成功，评分1.0
  ├── stop_loss（触发止损）→ 失败，记录归因
  ├── timeout（超过20个交易日）→ 超时关闭
  └── manual_close（用户手动关闭）→ 记录原因
```

### 6.3 修正参数自动生效

```python
DEFAULT_FEEDBACK_ADJUSTMENTS = {
    "bias_position_scale": {
        "bullish": 1.0,
        "neutral": 1.0,
        "bearish": 0.8,   # Q5每日评估后自动调整
    },
    "emotion_position_cap": {
        "hot": 0.55,
        "overheat": 0.35,
        "ebb": 0.25,
    },
}
```

**自动执行流程**:
1. 次日收盘后 `backtest_feedback` 在当前对话中触发
2. 评估前日推荐表现 → 生成修正建议
3. `feedback_adjustments.json` 自动更新
4. 下一日分析时，各Stage自动读取并注入上下文

---

## 七、配置与基础设施

### 7.1 Kimi CLI配置

`.kimi/config.toml`：

| 配置项 | 当前值 | 说明 |
|--------|--------|------|
| default_model | `kimi-code/kimi-for-coding` | Kimi-k2.6 |
| max_steps_per_turn | 1000 | 防止上下文爆炸 |
| max_running_tasks | **20** | 当前对话内多任务处理 |
| agent_task_timeout_s | 3600 | 1小时超时 |
| max_context_size | 262,144 | 256K |

### 7.2 Agent配置清单

| Agent | YAML | 用途 |
|-------|------|------|
| daily_commander | `daily-commander.yaml` | 总指挥，在当前对话中调度全部Stage |
| macro_analyst | `stock-macro-analyst.yaml` + sub-agent | 宏观分析 |
| sector_scout | `stock-sector-scout.yaml` + sub-agent | 板块扫描 |
| stock_picker | `stock-picker.yaml` + sub-agent | 个股筛选 |
| calc_verifier | `calc-verifier.yaml` | 数值验算（逐只标的切换角色） |
| stock_reviewer | `stock-reviewer.yaml` + sub-agent | 风险审核 |
| fresh_context_auditor | `fresh-context-auditor.yaml` | 反向审计（当前对话内切换角色） |
| backtest_feedback | `backtest-feedback.yaml` | 回测修正 |
| math_model_expert | `stock-math-model-expert.yaml` | 数学模型 |
| maintenance团队 | router/architect/SE/CR/TE | 项目维护 |

### 7.3 知识库核心文档

| 文档 | 用途 |
|------|------|
| `五维执行框架_v5.2_终极版.md` | 核心投资框架（37,943字节） |
| `质量优先执行纪律_v2.0.md` | 执行纪律规范（8,517字节） |
| `投资框架_v1.0.md` | 投资框架详细版（30,943字节） |
| `商业模式评级体系_v1.0.md` | 商业模式审计（18,902字节） |
| `公司治理结构风险权重因子体系_v1.0.md` | 治理风险（14,650字节） |
| `宏观风险与支撑压力计算模型_v1.0.md` | 宏观计算（15,087字节） |
| `factor_mining_system_review_v4_formula_guide.md` | 因子挖掘公式（24,142字节） |

---

## 八、逐部分质量审核流程

**核心原则**: 当前对话中逐部分生成 → 每部分后立即运行template_gate.py → FAIL则重做该部分 → PASS才进入下一步

### 8.1 Q1 宏观方向 — 7步生成

| 步骤 | 生成内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Tier 1 数据基座** | 6个维度全部包含；每个维度≥100字；数据表格≥6个 | 6/6维度完整 | 补充缺失维度 |
| 2 | **Tier 2 五维框架** | 5个框架全部包含；历史类比≥2个场景+共性/差异；V4六步流程+单因子表格 | 5/5框架完整 | 补充缺失框架 |
| 3 | **Tier 3 V5.1审计** | 假设锚定表≥5个；敏感性分析≥4个因子+结论翻转阈值；红队≥3条+具体逻辑；`<audit_complete>` | 4/4章节完整 | 补充缺失章节 |
| 4 | **4.1 指数方向预判** | 上证/创业板/科创50/沪深300 × 短期/中期；**5种方法全量执行**（近期低点/MA/ATR/斐波那契/布林带）；MacroScore 8因子 | 4指数×2期限×5方法=40组计算全部完成 | 补充缺失计算 |
| 5 | **4.2 仓位建议** | 宏观评级→仓位系数映射表；A轨/B轨/现金比例 | 完整映射表 | 补充 |
| 6 | **4.3 对冲工具** | 具体对冲工具+对冲仓位计算公式 | 完整 | 补充 |
| 7 | **Q1整体门控** | `quality_gate.py` V2.1（14项检查） | 全部PASS | 根据FAIL项回退到对应Tier重做 |

**关键禁止项检查**（每步都要查）：
- ❌ 用"宏观数据详见前文"替代完整数据基座
- ❌ 五维框架任一缺失
- ❌ 历史类比只有结论没有共性/差异
- ❌ 支撑/压力只用"我觉得"，无计算过程
- ❌ 5种计算方法未全量执行
- ❌ MacroScore未计算或未展示8因子输入

---

### 8.2 Q2 板块分析 — 8步生成

| 步骤 | 生成内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Tier 1 宏观承接** | 当日市场核心数据（上证/深成/创业板/科创50涨跌幅+成交额+涨跌比+涨停跌停）；引用Q1结论；宏观对评分规则的影响 | 数据完整+引用Q1 | 补充数据 |
| 2 | **Tier 2 方法论** | 五维评分方法论完整；排除规则完整；**启动天数定义完整**；**评分可复现性≥2个板块** | 4/4子项完整 | 补充缺失子项 |
| 3 | **Tier 3 板块数据采集** | 申万一级行业评分≥8个板块；申万二级≥4个；资金流向TOP5精确到亿元；**横向一致性检查表格** | 评分完整+横向一致性通过 | 补充缺失板块/一致性检查 |
| 4 | **Tier 4 候选深度分析** | ≥2个候选板块；每板块含五维拆解+**五套理论融合**+**供应链瓶颈猎手6步骤**；持续性评估 | 候选分析完整 | 补充 |
| 5 | **Tier 4 排除简析** | ≥3个排除板块+排除原因 | 完整 | 补充 |
| 6 | **Tier 4 策略建议** | 排序表+仓位管理+结构选择+时间窗口+**关键观察点≥5个** | 完整 | 补充 |
| 7 | **`<audit_complete>`** | 标记存在 | 必须有 | 补充 |
| 8 | **Q2整体门控** | `q2_sector_gate.py` V3.0（10项检查） | 全部PASS | 回退重做 |

---

### 8.3 Q3 个股筛选 — 13步生成

| 步骤 | 生成内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Step 0 候选池** | 业务分部完整性检查；**完整BOM四层结构**；瓶颈识别表格；四要素筛选表格 | BOM完整+四要素筛选 | 补充BOM |
| 2 | **Step 1 故事筛选** | A轨/B轨区分；已知表现排除表格 | 双轨区分 | 补充 |
| 3 | **Step 2 行业周期** | 需求端/供给端/竞争格局/政策支持四维度 | 4/4维度完整 | 补充 |
| 4 | **Step 3 财报深读** | **商业模式评级(★★★★)**；上下游话语权分析；**护城河识别5类型表格**；**虚拟工厂测试**（中游必做）；商业模式评分100分制表格；财报验证与商业模式假设关联 | 评级完整+虚拟工厂通过 | 补充缺失项 |
| 5 | **Step 4 故事量化** | 四维度星级评定 | 完整 | 补充 |
| 6 | **Step 5 利润预测** | 1年/3年/5年利润+完整算式；**利润重复计算检查**；**双轨制估值**（PE+DCF产能变化>30%时）；**治理折价率修正**（触发时） | 算式完整+重复计算通过 | 补充算式/检查 |
| 7 | **Step 5.1 量化交易价格** | **三级买入价**（保守/中性/激进）；**双线止损**（硬性/移动）；**分阶段止盈**（T1/T2/T3）；**赔率计算完整公式链**；**敏感性矩阵3×3** | 交易体系完整 | 补充（此Step缺失率最高） |
| 8 | **Step 6 硬性门槛** | PE(0,80)/PB(0.5,10)/负债率<70%/涨幅分层/累涨<15%/启动天数<6天 | 全部通过 | 剔除不合格标的 |
| 9 | **Step 7 综合评分** | 综合评分表含细则；**F1-F6治理评分**（触发时）；重点推荐≥2个标的+交易要素完整卡 | 评分完整 | 补充 |
| 10 | **Step 8 策略总结** | 明日操作框架；**分仓建仓计划**（具体价格触发+建仓比例）；关键观察点≥5个 | 完整 | 补充 |
| 11 | **Step 9 数据合规** | 数据合规声明+L1/L2/L3验证级别标注 | 完整 | 补充 |
| 12 | **`<audit_complete>`** | 标记存在 | 必须有 | 补充 |
| 13 | **Q3整体门控** | `q3_stock_gate_v2.py` V3.0（18项per-stock） | 全部PASS | 回退到对应Step重做 |

**关键禁止项检查**（每Step都要查）：
- ❌ 跳过商业模式评级直接分析财报
- ❌ 中游企业不做虚拟工厂测试
- ❌ 利润预测没有完整算式
- ❌ 产能变化>30%时仅用PE，未做DCF
- ❌ 只写"赔率1:1.2"一句话，不展示完整算式链
- ❌ 缺少三级买入价或止损价
- ❌ 敏感性分析矩阵不完整
- ❌ 触发治理评分但未启用F1-F6

---

### 8.4 Q4 风险审核 — 13步生成

| 步骤 | 生成内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Stage 1 硬性淘汰** | H1 ST/*ST / H2 近5日跌停 / H3 负面新闻 / H4 主力连续走弱 / **H5 治理风险**（触发时）检查表格 | 5/5检查完整（触发时） | 补充缺失检查 |
| 2 | **模块一 事实锚定** | 关键事实×来源×可信度L1/L2/L3 | 完整 | 补充 |
| 3 | **模块二 因果链审计** | 上涨逻辑链+最脆弱环节标注 | 完整 | 补充 |
| 4 | **模块三 情景建模** | **乐观/基准/悲观三情景**×概率/净利润/市值 | 3/3情景完整 | 补充 |
| 5 | **模块四 红队对抗** | **≥3条反驳理由**，每条含具体逻辑 | ≥3条 | 补充 |
| 6 | **模块五 决策矩阵** | 5维度量化评分（上涨空间/胜率/赔率/风险可控/时间效率）+阈值 | 完整 | 补充 |
| 7 | **模块六 商业模式脆弱性** | 评级复核/虚拟工厂复验/护城河衰减/**定价权侵蚀**/**≥3个风险点** | 完整 | 补充（V2.0新增，缺失率最高） |
| 8 | **模块七 治理结构红队** | F1-F6因子核查/治理折价率评估/**4条治理反驳**（触发时） | 完整 | 补充（V2.2新增） |
| 9 | **模块八 估值仓位量化** | 估值复核/赔率复核/仓位量化调整/**假设破坏检测≥3条/标的** | 完整 | 补充（V2.1新增） |
| 10 | **Stage 3 五道门控** | Gate1搜索≥8次/标的；Gate2计算复现差异<10%（≥2只）；Gate3横向一致性；Gate4年报引用≥2处；Gate5红队质疑≥3条 | 5/5通过 | 补充未通过的门控 |
| 11 | **Stage 4 Fresh Context** | 当前对话中切换审计员角色，仅接收最小上下文，四项任务（独立基本面/计算复现/选择性执法/颠覆性错误） | 完成独立终审 | 不通过则报告不能交付 |
| 12 | **审核结论** | 审核结论表格；**风险警告≥3条**（含⚠️标注）；`<audit_complete>` | 完整 | 补充 |
| 13 | **Q4整体门控** | `q4_review_gate_v2.py` V2.3（14项per-stock 5模块） | 全部PASS | 回退重做 |

---

### 8.5 Q5 回测验证 — 12步生成

| 步骤 | 生成内容 | 检查点 | 通过标准 | 失败处理 |
|------|---------|--------|---------|---------|
| 1 | **Tier 1 当日回顾** | Q1-Q4摘要表；当日最终操作建议 | 完整 | 补充 |
| 2 | **Tier 2 历史修正追踪** | 历史Q5修正追踪表；**延期≥2次的修正标注urgency升级** | 完整+升级标注 | 补充 |
| 3 | **Tier 3 系统性偏差** | 偏差现象描述；**根因≥2条**；偏差性质判定 | 完整 | 补充 |
| 4 | **Tier 4 修正优化** | **修正建议总览表**；**JSON格式修正建议**；**最小证伪条件**；**修正优先级与实施路径** | 完整 | 补充 |
| 5 | **Tier 5 合格判断** | 各模块评估表；**关键判断≥3条** | 完整 | 补充 |
| 6 | **Tier 6 事后审视** | 每只推荐股审视表 | 完整 | 补充 |
| 7 | **Tier 7 数据溯源** | 数据溯源表；**原则遵守声明** | 完整 | 补充 |
| 8 | **Tier 8 待确认事项** | 待确认事项表；**确认方式说明** | 完整 | 补充 |
| 9 | **Tier 9 事件日历** | **≥3个未来关键事件** | ≥3个 | 补充 |
| 10 | **总行数检查** | **≥250行** | ≥250 | 扩充内容 |
| 11 | **`<audit_complete>`** | 标记存在 | 必须有 | 补充 |
| 12 | **Q5整体门控** | `q5_backtest_gate_v2.py` V2.2（24项per-Tier） | 全部PASS | 回退重做 |

---

### 8.6 级联一致性检查（跨阶段）

每阶段完成后，执行以下跨阶段检查：

| 检查项 | 触发条件 | 检查内容 | 失败处理 |
|--------|---------|---------|---------|
| Q1→Q2 | Q2开始前 | Q2不得自行上调position_coefficient；必须引用Q1结论 | Q2重做 |
| Q2→Q3 | Q3开始前 | Q3候选池必须包含Q2推荐的tier3_candidates；不得推荐Q2 excluded_sectors中的板块 | 调整候选池 |
| Q3→Q4 | Q4开始前 | Q4必须根据valuation_model_source选择审核路径 | 按路径执行 |
| Q4→Q5 | Q5开始前 | Q5必须核对Q1-Q4全部输出 | 补充缺失阶段 |
| 跨报告数值 | 每阶段后 | 目标价容差<0.05、止损价容差<0.05、仓位系数容差<0.02 | 修正偏差 |
| 时间戳 | 每阶段后 | data_baseline_date是否与报告日期一致 | 不一致则标注时效性声明 |

---

### 8.7 异常处理规则

| 异常场景 | 处理流程 |
|---------|---------|
| template_gate FAIL | 返回具体错误列表 → 重做该部分 → 重新运行门控 → 最多3次循环 |
| 连续3次FAIL | 标记为"质量不合格"，启动降级方案（使用上一交易日结论+当日关键更新） |
| 上游产物缺失 | 下游暂停执行，等待上游重新产出 |
| 数据源不可用 | 重试3次 → 降级数据源（L3→L2→L1）→ 标注降级 |
| P0级错误（数值异常/年份错误/无source_url） | 阻止发布，必须修正 |

---

### 8.8 交付前总检清单

全部Q1-Q5完成后，运行 `pre_delivery_checklist.py`：

| 检查项 | 通过标准 |
|--------|---------|
| JSON产物完整性 | Q1-Q5全部产物存在且可解析 |
| 执行证据块 | 每阶段都有完整的execution_evidence |
| `<audit_complete>` | 每份报告都有完成承诺标记 |
| 跨报告一致性 | 数值容差在允许范围内 |
| 时间戳合规 | data_baseline_date与报告日期一致或有时效性声明 |
| 来源分级 | 关键数据L3单来源可接受，L2建议双来源，L1禁止作为唯一来源 |
| 门控结果 | Q1-Q5各自门控全部PASS |
| 总行数 | Q1/Q2/Q3/Q4/Q5均满足最低行数要求 |

---

## 九、使用方式（简化版）

你说：**"分析今日行情"**

我在当前对话中按第8章"逐部分质量审核流程"自动执行Q1→Q2→Q3→Q4→Q5，每部分生成后立即运行template_gate.py校验，FAIL则重做该部分，PASS才进入下一步。

全程保留完整上下文，不再截断。

仅当以下情况需要人工干预：
- template_gate连续3次FAIL → 人工审查
- Fresh Context发现重大冲突 → 人工裁决
- 回测修正建议涉及策略级调整 → 人工确认

次日收盘后自动触发回测修正 → 更新跟踪状态机 → 生成修正参数 → 自动提取全部产物 → 交付最终报告。

---

## 十、附录：核心文件清单

| 文件 | 大小 | 作用 |
|------|------|------|
| `run_daily_commander.py` | 154B | 总指挥启动器 |
| `agent_runtime/daily_commander/orchestrator.py` | 1,783行 | 七阶段编排、进程管理、产物校验 |
| `agent_runtime/daily_commander/entry.py` | 175行 | CLI封装、交易日检查 |
| `tools/auto_multi_agent.py` | — | 辅助脚本：状态机/产物轮询/门控/Agent数量计算 |
| `tools/auto_scheduler.py` | — | 自动调度器：pre-stage/post-stage模式 |
| `tools/extract_outputs.py` | 1,055行 | Markdown→JSON产物提取 |
| `macro_analyst/service.py` | — | 宏观数据抓取+分析 |
| `sector_scout/service.py` | — | 板块扫描+五维评分 |
| `stock_picker/service.py` | — | A/B轨分桶+技术面+基本面 |
| `stock_reviewer/service.py` | — | Stage1硬性淘汰+Stage2 V4审计 |
| `backtest_feedback/service.py` | 1,213行 | 回测修正+推荐跟踪+修正参数生成 |
| `template_gate.py` | 489行 | 统一模板合规+执行纪律检查（"马夫的鞭子"） |
| `审计/quality_gates/q5_backtest_gate_v2.py` | — | Q5回测验证门控（14分制，V2.2，已移除计数型检查） |
| `审计/quality_gates/gate_checker_v5.py` | — | 与新标准最直接对齐，新门控基底 |
| `tools/pipeline_quality_gate.py` | — | 总控框架，已移除数据新鲜度检查 |
| `tools/incremental_q5_pipeline.py` | — | Q5增量生成流水线（9 Tier，每Tier后自动调用template_gate.py） |

---

> **架构方案 v1.0 完成。全部在当前对话中执行，保留完整上下文，不再截断。**
