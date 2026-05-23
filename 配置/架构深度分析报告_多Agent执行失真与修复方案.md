# StockAI 架构深度分析报告

> **主题**: 多Agent执行架构的理想与现实 — 失真诊断与修复方案
> **分析日期**: 2026-05-22
> **核心结论**: 项目设计了一个"多Agent分布式流水线"愿景，但技术现实是"单Agent单对话顺序执行"。当前复杂的门控/增量/审核机制本质上是在弥补"缺乏真正多Agent"的缺陷。

---

## 一、理想架构 vs 现实架构

### 1.1 理想架构（设计文档描绘的）

```
┌─────────────────────────────────────────────────────────────┐
│                    总指挥Agent (Orchestrator)                 │
│         调度5个独立Agent，每个有独立上下文和角色                │
└─────────────────────┬───────────────────────────────────────┘
                      │
    ┌─────────┬───────┴───────┬─────────┬─────────┐
    ▼         ▼               ▼         ▼         ▼
┌───────┐ ┌───────┐     ┌───────┐ ┌───────┐ ┌───────┐
│ Q1    │ │ Q2    │     │ Q3    │ │ Q4    │ │ Q5    │
│ Macro │ │ Sector│     │ Stock │ │ Risk  │ │Backtst│
│ Agent │ │ Agent │     │ Agent │ │ Agent │ │ Agent │
└───┬───┘ └───┬───┘     └───┬───┘ └───┬───┘ └───┬───┘
    │         │             │         │         │
    └─────────┴─────────────┴─────────┴─────────┘
                      │
              ┌───────┴───────┐
              ▼               ▼
        ┌───────────┐   ┌───────────┐
        │ 门控Agent  │   │ 审计Agent  │
        │ (独立判定) │   │ (Fresh Ctx)│
        └───────────┘   └───────────┘
```

**理想架构的核心特征**：
1. **上下文隔离**：Q1 Agent不知道Q4要审核什么，Q3 Agent不知道Q2推荐了哪些板块
2. **角色专业化**：每个Agent只训练/擅长一个领域
3. **产物契约**：严格的JSON Schema，机器可读，自动验证
4. **失败隔离**：Q3 FAIL不影响Q1/Q2的产物
5. **并行执行**：Q1的Tier 1-2可以和Q2的ch1-2并行（如果数据允许）

### 1.2 现实架构（实际执行的）

```
┌─────────────────────────────────────────────────────────────┐
│              单一Kimi CLI Agent（当前对话）                    │
│    在同一个上下文中，按顺序生成Q1→Q2→Q3→Q4→Q5               │
│    "一人分饰五角"                                              │
└─────────────────────────────────────────────────────────────┘
                      │
        ┌─────────────┼─────────────┐
        ▼             ▼             ▼
   ┌─────────┐  ┌─────────┐  ┌─────────┐
   │ 增量流水 │  │ 质量门控 │  │ 文件系统│
   │ 线脚本   │  │ 脚本     │  │ 产物传递│
   │ (Python)│  │ (Python)│  │ (Markdown)│
   └─────────┘  └─────────┘  └─────────┘
```

**现实架构的核心问题**：
1. **上下文污染**：Agent生成Q3时，已经知道了Q4的所有审核要求，会自我审查
2. **角色混淆**：Agent在Q1阶段就会考虑"这个结论Q2能不能承接"
3. **产物脆弱**：传递依赖Markdown解析，没有JSON Schema验证
4. **串行瓶颈**：所有阶段必须顺序执行，无法真正并行
5. **深度稀释**：Agent的注意力被分散到5个阶段，每个阶段的分析深度降低

---

## 二、失真诊断：三个层面的问题

### 2.1 执行层面失真

| 设计意图 | 实际执行 | 失真后果 |
|---------|---------|---------|
| Q1 Agent独立判断宏观方向 | 同一个Agent在Q1时就考虑Q2/Q3/Q4的约束 | Q1分析不纯粹，过早自我审查 |
| Q3 Agent独立选股 | Agent知道Q4要审核"利润重复计算"，提前规避 | Q3不敢给出激进预测，分析保守化 |
| Q4 Agent Fresh Context | 同一个Agent刚刚写完Q3，"独立"是伪命题 | Fresh Context审计流于形式 |
| 并行Agent提高效率 | 所有阶段串行，一个FAIL全部阻塞 | 时间效率低，紧急时质量妥协 |

**根本原因**：单Agent的上下文无法真正隔离。Agent在生成Q1时已经"知道"了后续所有阶段的要求，这种"全知视角"导致每个阶段的分析都变成了"全局优化"而非"局部最优"。

### 2.2 架构层面失真

| 设计意图 | 实际实现 | 失真后果 |
|---------|---------|---------|
| 产物契约严格传递 | Markdown报告中的文字提取 | Q2可能读错Q1的position_coefficient |
| 门控Agent独立审核 | 规则脚本做关键词匹配 | 只能检查"有没有"，不能检查"对不对" |
| 增量生成保质量 | 文件管理工具 | 模型输出长度限制才是质量瓶颈 |
| 断点续传防丢失 | JSON状态文件 | 人类必须手动介入，无法自动恢复 |

**根本原因**：用工程工具（Python脚本）弥补AI架构的缺陷。增量流水线、门控脚本、pre-commit hook都是"工程补丁"，不是"架构设计"。

### 2.3 认知层面失真

| 设计文档给人的印象 | 实际能力 | 风险 |
|-------------------|---------|------|
| "多Agent流水线保证质量" | 单Agent顺序生成 | 用户误以为质量有保障 |
| "门控24项检查防止错误" | 关键词+行数检查 | 分析错误无法被发现 |
| "回测验证形成迭代飞轮" | 手动对比预测vs实际 | 模型偏差长期不自知 |
| "Fresh Context独立审计" | 同一Agent自我审查 | 审计流于形式 |

**根本原因**：文档描述的愿景超越了技术现实。模板、门控、SOP给人一种"工业化流水线"的印象，但核心仍是一个LLM在生成文本。

---

## 三、为什么当前架构仍然有价值？

尽管存在失真，当前架构并非毫无意义：

### 3.1 增量生成的真正价值

增量流水线的核心价值不是"自动化"，而是**认知聚焦**：
- 让Agent每次只focus在一个小任务上
- 减少单次输出的token量，提高信息密度
- 人类可以中途干预，修正方向

这在单Agent限制下仍然是有效的质量提升手段。

### 3.2 门控的真正价值

门控的核心价值不是"发现分析错误"，而是**防止偷工减料**：
- 确保Agent不省略强制章节
- 确保最低内容深度
- 建立质量标准的心理锚点

这在当前阶段已经足够有用。

### 3.3 模板的真正价值

模板的核心价值不是"限制创造力"，而是**标准化输出**：
- 减少每次生成的格式差异
- 确保下游能正确解析上游产物
- 建立可比较的基准

---

## 四、修复方案：从"伪多Agent"到"准多Agent"

### 4.1 阶段1: 产物契约JSON化（立即实施，1-2天）

**当前问题**：产物传递依赖Markdown解析，脆弱且易错。

**修复**：每个阶段强制输出JSON产物，建立严格的Schema。

```
data/products/{DATE}/
  Q1_product.json        ← Q1 Agent产出
  Q2_product.json        ← Q2 Agent读取Q1_product.json → 产出
  Q3_product.json        ← Q3 Agent读取Q2_product.json → 产出
  Q4_product.json        ← Q4 Agent读取Q3_product.json → 产出
  Q5_product.json        ← Q5 Agent读取Q1-Q4_product.json → 产出
```

**Q1_product.json Schema示例**：
```json
{
  "version": "2.0",
  "date": "2026-05-22",
  "macro_rating": "中性",
  "position_coefficient": 0.60,
  "key_factors": ["社融回升", "美债上行"],
  "predictions": {
    "000001.SH": {
      "5d": {"direction": "down", "prob_up": 0.45, "confidence": "low"},
      "20d": {"direction": "neutral", "prob_up": 0.50, "confidence": "medium"},
      "60d": {"direction": "down", "prob_up": 0.42, "confidence": "low"}
    }
  },
  "support_levels": [...],
  "resistance_levels": [...],
  "gate_result": "PASS",
  "gate_score": "20/24"
}
```

**下游Agent Prompt修改**：
```markdown
## 输入数据（强制）
你必须先读取上游产物文件：data/products/{DATE}/Q{N-1}_product.json
如果文件不存在或字段缺失，你必须停止执行并报告错误。

读取后，在你的报告中明确列出：
- 上游position_coefficient = X.XX
- 上游macro_rating = "XXX"
- 上游focus_sectors = ["XXX", "YYY"]

如果你的分析与上游产物矛盾，你必须解释原因。
```

**门控新增检查项**：
```python
def check_product_json(report_path: Path, q_stage: str) -> dict:
    product_path = Path(f"data/products/{date}/Q{q_stage}_product.json")
    if not product_path.exists():
        return {"status": "FAIL", "error": "产物JSON不存在"}
    
    with open(product_path) as f:
        data = json.load(f)
    
    # Schema验证
    required_fields = SCHEMA_MAP[q_stage]
    missing = [f for f in required_fields if f not in data]
    if missing:
        return {"status": "FAIL", "error": f"产物JSON缺失字段: {missing}"}
    
    return {"status": "PASS"}
```

```python
# 1. 预测注册器（每日Q1生成后自动写入）
def register_prediction(date, predictions):
    with open("data/prediction_registry.jsonl", "a") as f:
        f.write(json.dumps({"date": date, "predictions": predictions}) + "\n")

# 2. 收盘数据拉取（每日盘后自动执行）
def fetch_market_data(date):
    # 使用akshare拉取指数/板块/个股收盘数据
    # 保存到 data/market_data/{date}.csv
    pass

# 3. 自动对比脚本（每日盘后自动执行）
def compare_predictions(date):
    # 读取当日预测 + 实际数据
    # 计算方向准确率、区间命中率、板块胜率、个股胜率
    # 保存到 data/accuracy_metrics/{date}.json
    pass

# 4. 模型准确率追踪（每周汇总）
def weekly_accuracy_report():
    # 读取最近N日的accuracy_metrics
    # 输出：Q1方向准确率趋势、Q2板块胜率趋势、Q3个股胜率趋势
    # 如果某指标连续下降，触发警报
    pass
```

### 4.3 阶段3: 计算门控（1个月）

**当前问题**：门控只能检查"有没有章节"，不能检查"计算是否正确"。

**修复**：提取报告中的计算式，用Python复现。

```python
def extract_calculations(report_text: str) -> list:
    """提取报告中的所有计算式"""
    # 匹配 ```python ... ``` 代码块
    # 匹配 净利润 = XXX × YYY 这类算式
    # 匹配 | 标的 | X元 | Y元 | 这类表格
    pass

def reproduce_calculation(calc: dict) -> dict:
    """用Python复现计算"""
    # 提取输入参数
    # 执行计算
    # 对比报告中的结果
    # 返回差异率
    pass

def check_calculations(report_path: Path) -> dict:
    """检查报告中的计算是否可复现"""
    text = open(report_path).read()
    calcs = extract_calculations(text)
    results = []
    for calc in calcs:
        result = reproduce_calculation(calc)
        results.append(result)
    
    failed = [r for r in results if r["diff_pct"] > 10]
    return {
        "status": "FAIL" if failed else "PASS",
        "failed_calcs": failed,
        "total_calcs": len(results)
    }
```

### 4.4 阶段4: 真正的Agent隔离（长期，依赖技术演进）

**当以下技术条件满足时，可以切换到真多Agent架构**：
- 可以启动多个独立的Kimi CLI会话
- 或者使用其他支持多Agent的框架（如AutoGen、CrewAI等）
- 产物JSON契约已经准备好了，可以直接复用

**切换成本**：低，因为阶段1-3已经建立了严格的产物契约。

---

## 五、立即可做的5件事（不增加技术复杂度）

### 事项1: 在每个Prompt中强制要求JSON产物输出

修改所有MASTER Prompt，在每个Tier/Step末尾增加：

```markdown
### 产物输出（强制）
在你的Markdown报告末尾，必须包含以下JSON块：

```json
{
  "stage": "Q1",
  "tier": "Tier 4",
  "version": "2.0",
  "date": "{DATE}",
  "key_outputs": {
    "position_coefficient": 0.60,
    "macro_rating": "中性",
    ...
  }
}
```
```

### 事项2: 在下游Prompt中强制要求"先读取上游JSON"

```markdown
## 前置检查（必须执行）
1. 读取 data/products/{DATE}/Q1_product.json
2. 确认以下字段存在且非空：
   - position_coefficient
   - macro_rating
   - key_factors
3. 如果任一字段缺失，停止执行并报告："上游产物不完整，无法继续"
4. 在你的报告中明确列出上游产物的关键字段值
```

### 事项3: 在门控中增加产物JSON检查

修改所有门控脚本，增加：
```python
def check_product_json_integrity(report_path, q_stage):
    # 检查对应的JSON产物是否存在且完整
    pass
```

### 事项4: 建立"预测注册表"

创建 `data/prediction_registry.jsonl`，每次Q1生成后追加一条记录。
这是回测闭环的基础设施。

### 事项5: 修改Q1 Prompt，强制输出多窗口概率预测

根据之前的分析，当前MacroScore不输出多时间维度的概率预测。需要在Q1 Prompt中强制要求：

```markdown
### 4.1+ 预测快照（供数据追踪使用）

```json
{
  "date": "{DATE}",
  "predictions": {
    "000001.SH": {
      "5d": {"direction": "down", "prob_up": 0.45, "confidence": "low"},
      "20d": {"direction": "neutral", "prob_up": 0.50, "confidence": "medium"},
      "60d": {"direction": "down", "prob_up": 0.42, "confidence": "low"}
    }
  }
}
```
```

---

## 六、核心结论

| 维度 | 当前状态 | 理想状态 | 差距 | 修复优先级 |
|------|---------|---------|------|-----------|
| Agent隔离 | 单Agent多角色 | 多Agent独立上下文 | 大 | 长期 |
| 产物契约 | Markdown文字 | JSON Schema | 中 | **P0** |
| 门控深度 | 关键词+行数 | 计算复现+逻辑验证 | 中 | P1 |
| 回测闭环 | 手动写报告 | 自动对比+指标追踪 | 大 | P1 |
| 并行执行 | 串行 | 部分并行 | 中 | 长期 |

**最重要的认知转变**：

> 当前架构的价值不在于"实现了多Agent流水线"，而在于"用工程工具最大化了单Agent的输出质量"。增量生成、门控检查、模板约束都是有效的质量提升手段，但它们不能替代"分析深度"。

> 真正的质量瓶颈不是"有没有模板"或"有没有门控"，而是"Agent在单次输出中能提供多深的分析"。所有架构改进都应该围绕这个核心目标：如何让Agent在有限的token内，输出更深、更准、更可验证的分析。

---

*分析完成。建议立即实施"产物契约JSON化"（阶段1），这是所有其他改进的基础设施。*
