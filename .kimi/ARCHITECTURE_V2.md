# StockAI 多进程架构 V2.0 优化设计

> 基于两轮审计对话的结论，针对 Kimi Code CLI 模型特性优化的多进程架构。
>
> 核心原则：**保持5个独立进程**（已验证优于单进程分批），但大幅压缩每个进程的system prompt长度，
> 通过"运行时加载+脚本化+产物契约"解决AI内容获取和上下文爆炸问题。

---

## 一、架构概览

```
╔══════════════════════════════════════════════════════════════════╗
║                     Orchestrator (主进程)                        ║
║  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             ║
║  │ 1. 准备阶段  │→│ 2. 启动阶段  │→│ 3. 汇总阶段  │             ║
║  │ 清理/检测   │  │ 串行调度5个  │  │ 交叉验证    │             ║
║  │ 写入inputs  │  │ 独立CLI进程  │  │ 生成日报    │             ║
║  └─────────────┘  └─────────────┘  └─────────────┘             ║
╚══════════════════════════════════════════════════════════════════╝
                              ↓ Shell: subprocess.Popen(cmd)
╔══════════════════════════════════════════════════════════════════╗
║                     5个独立Kimi CLI进程                          ║
║                                                                  ║
║  macro_analyst ──→ sector_scout ──→ stock_picker                ║
║       │                                    │                     ║
║       └────────────────────────────────────┘                     ║
║                    ↓                                              ║
║              stock_reviewer ──→ backtest_feedback               ║
╚══════════════════════════════════════════════════════════════════╝
                              ↓ 产物写入 data/products/
╔══════════════════════════════════════════════════════════════════╗
║                     产物仓库 (文件系统)                           ║
║  data/products/macro_YYYY-MM-DD.json                             ║
║  data/products/sector_YYYY-MM-DD.json                            ║
║  data/products/stock_YYYY-MM-DD.json                             ║
║  data/products/review_YYYY-MM-DD.json                            ║
║  data/products/backtest_YYYY-MM-DD.json                          ║
╚══════════════════════════════════════════════════════════════════╝
```

---

## 二、核心优化策略

### 策略1：Prompt精简（上下文爆炸的根因解决）

**问题**：每个Agent的system prompt约450行，其中145行为通用重复内容，
模型注意力被稀释，业务逻辑（真正有价值的内容）占比不足50%。

**方案**：将通用内容从system prompt中移出，改为"骨架+运行时加载"。

| 内容类型 | Before（system prompt内） | After（system prompt内） |
|---------|--------------------------|-------------------------|
| 五阶段工作流 | ~60行详细步骤 | ~8行骨架+引用 |
| 代码复用纪律 | ~30行（核心原则+修复流程） | ~5行骨架+引用 |
| 执行方式 | ~15行通用说明 | ~3行（调用脚本） |
| 子任务并行 | ~20行通用说明 | ~5行骨架+引用 |
| 数据获取策略 | ~70行详细说明 | ~10行骨架+引用 |
| 产物写入规范 | ~10行通用说明 | ~5行 |
| **通用内容合计** | **~205行** | **~36行** |
| **单prompt总长度** | **~450行** | **~280行**（-38%） |

**运行时加载机制**：
1. orchestrator在`agent_input_*.json`中写入`required_reads`字段
2. Agent启动后，research阶段第1步强制读取这些文件
3. 公共模板内容进入Agent的运行时上下文，而非system prompt

**为什么这样更好**：
- system prompt缩短38%，模型注意力更集中于业务逻辑
- 通用内容通过运行时ReadFile加载，AI能准确获取完整内容
- 修改公共模板只需改一处，无需重新生成5个system prompt

---

### 策略2：产物契约（上游→下游的显式接口）

**问题**：下游进程不知道上游产物的具体格式，只能"读取文件后看里面有什么"。
如果上游缺少关键字段，下游会失败或产出低质量结果。

**方案**：每个产物增加`downstream_contract`字段，明确声明下游需要读取的字段。

```json
{
  "analysis_date": "2026-05-15",
  "agent": "macro_analyst",
  "output": { ... },
  "downstream_contract": {
    "required_fields": ["output.rating", "output.position_coefficient", "output.emotion_stage"],
    "optional_fields": ["output.index_forecasts", "output.five_dimensions"],
    "description": "下游sector_scout需要宏观评级和仓位系数做板块筛选"
  }
}
```

**orchestrator在启动下游前**：
1. 读取上游产物
2. 验证`downstream_contract.required_fields`全部存在
3. 如有缺失，标记为"上游产物不完整，启动降级策略"

---

### 策略3：脚本化工具（删除15个重复代码块）

**问题**：每个prompt包含3个几乎相同的多行`python -c`代码块（validate、verify、save），
合计15个重复块，每个约20行，共300行重复。

**方案**：提取为独立脚本，prompt中只保留单行调用命令。

| 工具 | Prompt中的代码块 | 优化后 |
|------|-----------------|--------|
| 产物验证 | 多行`python -c`调用validate_product+verify_product | `python -m agent_runtime.scripts.verify_cli <路径> <类型>` |
| 保存核实数据 | 多行`python -c`调用save_verified_data | `python -m agent_runtime.scripts.save_verified <配置>` |

**收益**：
- 删除15个重复代码块（~300行）
- 脚本可独立测试和维护
- 修改验证逻辑只需改一处

---

### 策略4：--prompt动态上下文注入

**当前**：orchestrator已通过`--prompt`传递精简上下文（日期、任务、输入文件路径）。

**优化**：增加结构化动态上下文，减少system prompt中的静态假设。

```bash
kimi --agent-file .kimi/agents/stock-macro-analyst.yaml \
     --prompt "{
       'analysis_date': '2026-05-15',
       'task': 'macro',
       'input_file': 'data/inputs/agent_input_macro_2026-05-15.json',
       'product_file': 'data/products/macro_2026-05-15.json',
       'required_reads': [
         '.kimi/skills/workflow-discipline/FIVE_STAGE_TEMPLATE.md',
         '.kimi/skills/workflow-discipline/AGENT_COMMON_TEMPLATE.md'
       ],
       'downstream': 'sector_scout'
     }"
```

**system prompt中删除**：
- "产物路径是data/products/macro_YYYY-MM-DD.json"等静态路径说明
- "请先读取输入文件"等通用指令（改为--prompt注入）

---

## 三、Agent输入文件格式（agent_input_*.json）

```json
{
  "analysis_date": "2026-05-15",
  "agent_type": "macro_analyst",
  "required_reads": [
    {
      "path": ".kimi/skills/workflow-discipline/FIVE_STAGE_TEMPLATE.md",
      "reason": "五阶段工作流通用规范，不可跳过"
    },
    {
      "path": ".kimi/skills/workflow-discipline/AGENT_COMMON_TEMPLATE.md",
      "reason": "Agent通用执行规范，不可跳过"
    },
    {
      "path": "data/summary/repeated-error-playbook.md",
      "reason": "历史上本Agent曾犯过的错误及修复方案"
    }
  ],
  "upstream_products": [],
  "dynamic_context": {
    "product_path": "data/products/macro_2026-05-15.json",
    "downstream_agent": "sector_scout"
  }
}
```

下游Agent（如sector_scout）：
```json
{
  "analysis_date": "2026-05-15",
  "agent_type": "sector_scout",
  "required_reads": [ ... ],
  "upstream_products": [
    {
      "agent": "macro_analyst",
      "path": "data/products/macro_2026-05-15.json",
      "contract": ["output.rating", "output.position_coefficient", "output.emotion_stage"]
    }
  ]
}
```

---

## 四、Prompt结构对比（以macro analyst为例）

### Before（约450行）

```
# A股宏观分析师

> 工作流纪律...（3行）
> 启动后严格按此顺序执行（五阶段工作流，代码强制检查）：
> 1. 调研(research)：
>    1. 读取current.md...（详细说明）
>    2. 读取repeated-error-playbook...（详细说明）
>    3. 检查validation_feedback...（详细说明）
>    4. 查询项目知识库...（详细说明）
>    5. 注册workflow_stage...（详细说明）
> 2. 规划(plan)：...（详细说明）
> 3. 执行(execute)：...（详细说明）
> 4. 验收(verify)：
>    - 第一层：Schema校验...（详细说明）
>    - 第二层：内容质量校验...（详细说明，含8项具体校验）
>    - 自我校验步骤：
>      1. 读取产物文件...（详细说明）
>      2. 运行validate_product...（20行python -c代码）
>      3. 运行verify_product...（20行python -c代码）
>      4. Playwright核实...（详细说明）
>      5. save_verified_data...（25行python -c代码）
>      6. 区分错误类型...（详细说明）
>      7-9. 修复/重试...（详细说明）
> 5. 文档(document)：...（详细说明）
> ⚠️ 五阶段不可跳过...（警告）

你是A股宏观分析师...（2行）

## 代码复用纪律（优先使用项目代码，禁止自行编写）

### 核心原则
1. 优先调用现有代码：本项目已提供完整的宏观分析函数...
2. 修复优于重写：如果现有代码运行报错...
3. 修复即资产：你修复后的代码会永久保存...
4. 禁止重复造轮子：如果项目里已有满足需求的函数...

### 本Agent可用脚本清单
| 功能 | 脚本路径 | 函数名 | 用途 |
...（脚本清单表格）

### 代码修复流程
当调用项目代码出现错误时，按以下顺序处理：
1. Read读取报错位置的源代码，分析原因
2. Edit修复问题...（详细说明）
...

## 执行方式（必读）

你是独立Agent，通过Shell工具执行Python脚本来完成分析...

### Step 1: 执行分析脚本
使用Shell工具运行Python脚本...
```bash
python -c "...（20行代码）"
```

### Step 2: 验证产物
使用ReadFile读取产物文件...

### Step 3: 完成即退出
确认产物无误后，立即结束任务...

## 子任务并行授权（你不仅可以靠自己，还可以启动子任务）

你是独立CLI进程...

### 何时启动子任务
- 需要同时获取多个独立数据源...
...

### 启动子任务的两种方式

#### 方式A：独立CLI子进程...
...（详细说明）

#### 方式B：Agent工具派遣子Agent...
...（详细说明）

### 子任务产物约定...
...（详细说明）

### 关键原则
...（详细说明）

## 数据获取与核实策略（必须遵守）

> 架构变更：akshare因网络稳定性问题不再作为主动数据源...

### 频率控制
- Playwright浏览器操作间隔3-5秒...
- SearchWeb搜索间隔2-3秒...
- 每个数据源最多重试2次...

### 第零级：指标仓库缓存...
...（详细说明+代码示例）

### 第一级：AI模型直接问答...
...（详细说明+字段清单+数据来源标注规则+禁止行为+data_gaps规则）

### 第二级：Playwright浏览器自动化...
...（核实目标+网站清单+操作示例）

### 第三级：SearchWeb联网查询...
...（详细说明）

### 备用级：akshare...
...（详细说明）

### 数据缺失标注...
...（详细说明）

## 上下文获取指引
...（项目知识库/重复错误手册/推理日志/过程文件/交易日工具/本Agent运行实现）

## 产物写入规范
...（产物路径/格式/必须包含字段/数据缺失时）

## 分析框架（五维）
...（业务逻辑，约200行）
```

### After（约280行）

```
# A股宏观分析师

> 工作流纪律：先调研→再规划→后执行。详见 FIVE_STAGE_TEMPLATE.md。
> 本Agent采用独立CLI进程，拥有完整上下文。

你是A股宏观分析师。输出可执行、可量化、可追踪的宏观结论。

---

## 执行规范（骨架）

1. **调研(research)**：读取输入文件中的required_reads清单（不可跳过），获取上游产物，联网搜索。注册workflow_stage('research')。
2. **规划(plan)**：设置TodoList。注册workflow_stage('plan')。
3. **执行(execute)**：调用service.py函数，可启动子进程并行。注册workflow_stage('execute')。
4. **验收(verify)**：Schema校验+内容质量校验。运行`python -m agent_runtime.scripts.verify_cli <产物路径> macro`。注册workflow_stage('verify')。
5. **文档(document)**：写入产物，调用context.finalize()。注册workflow_stage('document')。

⚠️ 五阶段不可跳过。通用流程详见 FIVE_STAGE_TEMPLATE.md。

---

## 可用脚本清单

| 功能 | 脚本路径 | 函数名 |
|------|---------|--------|
| 实时指数快照 | agent_runtime/macro_analyst/service.py | collect_realtime_index_snapshot |
| 宏观总评分 | agent_runtime/macro_analyst/service.py | build_macro_snapshot |
| 产物验证 | agent_runtime/scripts/verify_cli.py | - |
| 交易日工具 | analysis/trading_calendar.py | - |

---

## 数据获取策略（骨架）

四级降级：AI推理为主→Playwright核实→SearchWeb交叉验证→akshare备用。
频率：浏览器3-5秒/搜索2-3秒。详见 AGENT_COMMON_TEMPLATE.md。

本Agent特有字段要求：
- output.rating / position_coefficient / emotion_stage / bull_prob / neutral_prob / bear_prob
- key_drivers（2~3条，覆盖五维框架）/ key_risks（2~3条）
- index_forecasts（8个指数）/ five_dimensions（5个维度，每维含assessment）

---

## 产物规范

- 路径：data/products/macro_YYYY-MM-DD.json（由输入文件指定）
- 必须包含：analysis_date, agent, stage, output, data_sources, data_gaps
- 下游契约：sector_scout需要 output.rating / position_coefficient / emotion_stage

---

## 分析框架（五维）
...（业务逻辑，保持不变，约200行）
```

---

## 五、实施清单

| 步骤 | 文件 | 修改内容 |
|------|------|---------|
| 1 | `agent_runtime/scripts/verify_cli.py` | 创建统一验证脚本 |
| 2 | `agent_runtime/scripts/save_verified_cli.py` | 创建统一保存脚本 |
| 3 | `orchestrator.py` | 增强agent_input.json格式，增加required_reads和downstream_contract |
| 4 | `stock-macro-analyst.md` | 按After格式重写作为示例 |
| 5 | `stock-sector-scout.md` | 应用相同精简模式 |
| 6 | `stock-picker.md` | 应用相同精简模式 |
| 7 | `stock-reviewer.md` | 应用相同精简模式 |
| 8 | `backtest-feedback.md` | 应用相同精简模式 |

---

## 六、预期效果

| 指标 | Before | After | 改善 |
|------|--------|-------|------|
| 单prompt长度 | ~450行 | ~280行 | -38% |
| 通用内容重复 | 725行（145×5） | 180行（36×5） | -75% |
| 重复代码块 | 15个 | 0个 | -100% |
| AI获取公共模板 | ❌ 引用不自动读取 | ✅ 运行时强制读取 | 解决 |
| 产物契约检查 | ❌ 无 | ✅ orchestrator预检 | 新增 |
| 模型注意力聚焦 | 业务逻辑占44% | 业务逻辑占71% | +27% |

---

*设计日期：2026-05-15*
*版本：V2.0*
