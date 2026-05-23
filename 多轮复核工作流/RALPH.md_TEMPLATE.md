---
# RALPH Loop 任务状态文件（多轮复核工作流 V3.0）
# 本文件是整个复核流程的唯一状态中心
# 所有Agent读取此文件获取当前状态，所有产出更新此文件
# Ralph Loop原则：文件系统作为记忆层，比LLM上下文更可靠

task: "[填写：分析任务名称]"
target_version: "[填写：被复核版本，如V4.5]"
max_iterations_per_agent: 5
reflect_every: 2
completion_promise: "AUDIT_COMPLETE"

current_round: 0
current_iteration: 0
overall_status: "not_started"  # not_started / in_progress / gated / completed

# 门控配置
gates:
  search_minimum: 8
  calc_verify: true
  cross_company_check: true
  annual_report_mandatory: true
  red_team_required: true
---

## Goals（目标清单，Agent逐项勾选）

### 前置检查（工作流纪律，不可跳过）

- [ ] **纪律一：先调研，后动手**
  - [ ] 已用 `Agent`/`SearchWeb`/`ReadFile`/`Grep` 执行调研
  - [ ] 调研产物已写入 `data/progress/research_YYYY-MM-DD.json`
  - [ ] 调研摘要包含：范围、关键发现、数据源
- [ ] **纪律二：先规划，后执行**
  - [ ] 已用 `SetTodoList` 设置可追踪的子任务
  - [ ] 规划文件已写入 `data/progress/plan_YYYY-MM-DD.md`
  - [ ] 复杂任务拆分 >= 3 个子任务，简单任务 >= 1 个
- [ ] **前置检查通过**：调研产物存在且规划文件存在

### 多轮复核目标

- [ ] Round 1: 基础数据核查（3 Agent + 1 红队）
- [ ] Round 2: 交叉验证（3 Agent + 1 红队）
- [ ] Round 3: 终审（3 Agent + 1 红队）
- [ ] Round 4: 反向审计（4 Agent全红队）
- [ ] Round 4.5: 修正报告（选择性执法/口径统一修正）
  - [ ] 修正背景（问题描述 + 修正范围表格）
  - [ ] 全局假设（参数表格 + 关键假设声明）
  - [ ] 逐标估值重算（代码块 + V4.X对比 + 差异原因）
  - [ ] 横向对比（汇总表 + 关键发现）
  - [ ] 方法论反思（确认偏见 + 缺陷表格）
  - [ ] 局限性声明（编号列表，每条含影响范围）
  - [ ] 完成承诺（`<audit_complete>`块）
- [ ] Round 5: 整合验证（Python自动化）

## Targets（被分析对象，从config读取）

| # | 公司 | 代码 | 状态 | 关注重点 |
|---|------|------|------|----------|
| 1 | [公司A] | [代码] | pending | [关注重点] |
| 2 | [公司B] | [代码] | pending | [关注重点] |
| 3 | [公司C] | [代码] | pending | [关注重点] |

## Evidence（证据链，每轮Agent产出链接）

### Round 0: 修正报告前置产物（如适用）
| 产物类型 | 文件路径 | 说明 |
|---------|----------|------|
| 审计补丁汇总 | `patches_YYYYMMDD/*.md` | 各轮审计补丁合集 |
| 原始模型文件 | `reports/YYYYMMDD/原始报告.md` | 被修正的原始报告 |
| 全局假设草稿 | `data/progress/assumptions_YYYYMMDD.md` | 修正前假设参数汇总 |

### Round 1: 基础数据核查
| Agent | 输出文件 | 关键发现 | 搜索次数 | 完成承诺 | 状态 |
|-------|----------|----------|----------|----------|------|
| 1A | `round1/agentA_output.md` | — | — | — | pending |
| 1B | `round1/agentB_output.md` | — | — | — | pending |
| 1C | `round1/agentC_output.md` | — | — | — | pending |
| 1R | `round1/agentR_output.md` | — | — | — | pending |

### Round 2: 交叉验证
| Agent | 输出文件 | 关键发现 | 搜索次数 | 完成承诺 | 状态 |
|-------|----------|----------|----------|----------|------|
| 2A | `round2/agentA_output.md` | — | — | — | pending |
| 2B | `round2/agentB_output.md` | — | — | — | pending |
| 2C | `round2/agentC_output.md` | — | — | — | pending |
| 2R | `round2/agentR_output.md` | — | — | — | pending |

### Round 3: 终审
| Agent | 输出文件 | 关键发现 | 搜索次数 | 完成承诺 | 状态 |
|-------|----------|----------|----------|----------|------|
| 3A | `round3/agentA_output.md` | — | — | — | pending |
| 3B | `round3/agentB_output.md` | — | — | — | pending |
| 3C | `round3/agentC_output.md` | — | — | — | pending |
| 3R | `round3/agentR_output.md` | — | — | — | pending |

### Round 4: 反向审计
| Agent | 输出文件 | 关键发现 | 搜索次数 | 完成承诺 | 状态 |
|-------|----------|----------|----------|----------|------|
| 4A | `round4/agentA_output.md` | — | — | — | pending |
| 4B | `round4/agentB_output.md` | — | — | — | pending |
| 4C | `round4/agentC_output.md` | — | — | — | pending |
| 4D | `round4/agentD_output.md` | — | — | — | pending |

## Verification（客观验证记录，Python脚本写入）

### Round 1 验证
- [ ] Python计算验证
- [ ] 横向一致性检查
- [ ] 年报引用验证
- [ ] 红队质疑响应

### Round 2 验证
- [ ] Python计算验证
- [ ] 横向一致性检查
- [ ] 年报引用验证
- [ ] 红队质疑响应

### Round 3 验证
- [ ] Python计算验证
- [ ] 横向一致性检查
- [ ] 年报引用验证
- [ ] 红队质疑响应

### Round 4 验证
- [ ] Python计算验证
- [ ] 横向一致性检查
- [ ] 颠覆性错误检查
- [ ] 红队质疑响应

## Iteration History（迭代历史，防止无限循环）

| 轮次 | 迭代 | Agent | 动作 | 结果 | 验证 | 状态 |
|------|------|-------|------|------|------|------|
| — | — | — | — | — | — | — |

## Issues（待解决问题，所有Agent共享）

### 致命（阻塞）
- [ ] —

### 重大（需关注）
- [ ] —

### 一般（记录）
- [ ] —

## Global Assumptions（全局假设，所有Agent共享）

| 假设 | 数值 | 税态 | 来源 | 状态 |
|------|------|------|------|------|
| 锂价 | — | — | — | pending |
| 汇率 | — | — | — | pending |
| 折现率 | — | — | — | pending |

## Notes（备注）

- —
