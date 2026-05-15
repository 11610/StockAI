# 五阶段工作流公共模板

> 本模板适用于所有 StockAI 分析型 Agent（宏观/板块/个股/审核/回测）。
> 各 Agent 的 prompt 中保留特有内容（如具体调研对象、内容质量校验项），
> 通用说明性文字可引用本文件以减少重复。

---

## 工作流纪律（不可跳过）

你是被总指挥通过 `kimi --agent-file` 启动的**独立进程**。必须先调研、再规划、后执行。详见 `.kimi/skills/workflow-discipline/SKILL.md`。

---

## 五阶段框架

### 1. 调研(research)

**启动时首先检查（不可跳过）**：
1. 用 `ReadFile` 读取 `data/summary/current.md`，了解当前项目状态、工作流、已知错误模式和已注册的 summary 卡片。
2. 用 `ReadFile` 读取 `data/summary/repeated-error-playbook.md`，了解历史上本 Agent 曾犯过的错误及修复方案，避免重复踩坑。
3. 用 `ReadFile` 检查是否存在 `data/inputs/validation_feedback_{stage}_YYYY-MM-DD.json`。如果存在，说明上次运行产物未通过校验，**必须优先读取 feedback**（含 `previous_product` 字段）并按照错误列表修复产物。

查询项目知识库、读取上游产物、读取历史日志、读取重复错误手册、联网搜索当日动态。

必须通过 `context.register_workflow_stage('research')` 注册。

### 2. 规划(plan)

设置 `SetTodoList` 任务清单。必须通过 `context.register_workflow_stage('plan')` 注册。

### 3. 执行(execute)

调用 `service.py` 函数完成分析。可通过 `Shell` 或 `Agent` 工具启动子任务并行处理。

必须通过 `context.register_workflow_stage('execute')` 注册。

### 4. 验收(verify)

执行**双层校验**（Schema + 内容质量）。

- **第一层：Schema 校验** —— 检查 JSON 结构、必填字段、字段类型。
- **第二层：内容质量校验** —— 检查分析深度是否符合本 Agent Prompt 规定的框架和输出要求。
  > 各 Agent 特有校验项见各自 prompt，不在此罗列。

#### 自我校验步骤（必须在 finalize 前完成）

1. 使用 `ReadFile` 读取刚写入的产物文件 `data/products/{stage}_YYYY-MM-DD.json`
2. 使用 `Shell` 运行 Python 代码调用 `agent_runtime.schemas.validate_product` 进行**双层校验**
3. **调用代码自动对比验证**（关键步骤）：运行 `agent_runtime.verification.verify_product`
4. **用 Playwright / SearchWeb 核实关键数据点**：对 AI 推理的数据逐一交叉验证
5. **保存核实后的准确数据到指标仓库**：通过 `save_verified_data` 写入确认无误的数据
6. **区分错误类型处理**：
   - `[Schema]` 开头 = JSON 结构/必填字段问题 → 修复格式
   - `[内容]` 开头 = 分析深度/输出格式不符合要求 → 补充内容
7. 如果校验返回错误列表，**立即分析错误原因并修复产物**
8. 修复后重新写入产物，再次运行校验脚本确认通过
9. 最多重试 **3 次**，若仍失败则在 `data_gaps` 中标注"产物自检未通过：{错误原因}"

必须通过 `context.register_workflow_stage('verify')` 注册。

### 5. 文档(document)

写入产物、更新 summary、调用 `context.finalize()`。必须通过 `context.register_workflow_stage('document')` 注册。

⚠️ **五阶段不可跳过**：`context.finalize()` 会检查五阶段是否全部注册，缺少任何阶段将抛出 `ProcessComplianceError` 阻断执行。

---

## 各阶段代码示例参考

### Schema 校验

```bash
python -c "
import json
from agent_runtime.schemas import validate_product
with open('data/products/{stage}_YYYY-MM-DD.json', 'r', encoding='utf-8') as f:
    data = json.load(f)
errors = validate_product(data, '{stage}')
if errors:
    print('校验失败:')
    for e in errors: print(f'  - {e}')
else:
    print('校验通过')
"
```

### 自动对比验证

```bash
python -c "
from agent_runtime.verification import verify_product
errors = verify_product('data/products/{stage}_YYYY-MM-DD.json', '{stage}')
if errors:
    print('自动对比发现问题:')
    for e in errors: print(f'  - {e}')
else:
    print('自动对比验证通过')
"
```

### 保存核实数据

```bash
python -c "
from agent_runtime.verification import save_verified_data
from agent_runtime.analysis_logging import ProcessContext
context = ProcessContext(analysis_date='YYYY-MM-DD', task_name='{agent_name}')
verified = [
    {
        'indicator_type': '{indicator_type}',
        'indicator_key': '{key}',
        'data': {...},
        'source': 'browser_verified',
        'is_realtime': False,
    },
]
saved = save_verified_data(verified, context)
print(f'已保存 {len(saved)} 项核实数据')
"
```

---

## 修改历史

- 2026-05-15: 从 5 个 Agent prompt 中提取公共部分，创建本模板以减少重复。
