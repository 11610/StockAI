# 多轮复核工作流（SOTA V3.0 — Ralph Loop融合版）

> **一句话说明**：将AI Agent的多轮并行审查，固化为可复用的本地工作流。融合Ralph Loop的"文件系统记忆 + 客观验证门控 + 自纠正循环"哲学，解决确认偏见、选择性执法、计算错误等审计盲区。

---

## 快速开始（5分钟上手）

### Step 1: 复制配置模板
```bash
cp config_template.yaml my_analysis.yaml
# 编辑 my_analysis.yaml，填写你的分析对象
```

### Step 2: 生成Agent提示词
```bash
python tools/generate_prompts.py --config my_analysis.yaml
# 输出到 prompts/generated/ 目录
```

### Step 3: 按轮次启动Agent
```
# Round 1: 复制 prompts/generated/round1/ 下的提示词到Kimi Code CLI
# 并行启动4个Agent（3正常 + 1红队）
# 等待完成...
```

### Step 4: 运行门控检查
```bash
python tools/gate_checker.py --round 1 --ralph RALPH.md
# 检查5道门控是否全部通过
```

### Step 5: 重复 Round 2 → Round 3 → Round 4 → Round 5

### Step 6: 整合报告
```bash
python tools/merge_reports.py --config my_analysis.yaml --ralph RALPH.md
# 报告输出到: 报告/{YYYY-MM-DD}/{主题}_复核报告_{版本}_{YYYY-MM-DD}.md
```

---

## 核心设计

### 五轮固定分工

| 轮次 | 名称 | Agent数 | Ralph模式 | 核心任务 |
|------|------|---------|-----------|---------|
| Round 1 | 基础数据核查 | 3+1红队 | Shared Context | 各公司独立核查数据来源、计算逻辑 |
| Round 2 | 交叉验证 | 3+1红队 | Shared Context + 自动横向触发 | 跨公司检查重复计算、资产归属、遗漏 |
| Round 3 | 终审 | 3+1红队 | Shared Context + reflect_every | 全板块逐一审核、计算精确复核 |
| Round 4 | 反向审计 | 4全红队 | **Fresh Context** | 全面质疑前三轮所有结论 |
| Round 5 | 整合验证 | Python自动化 | — | 全局计算验证、报告生成 |

### Ralph Loop融合的三条原则

1. **文件系统作为记忆层**：RALPH.md是状态中心，所有Agent读取/更新
2. **客观验证作为唯一出口**：完成承诺 + Python验算，Agent不能自我判断完成
3. **确定性坏在非确定性世界**：单次迭代可能不完美，但失败可预测，进展持久

---

## 目录结构

```
多轮复核工作流/
├── README.md                          # 本文件
├── 快速开始.md                         # 详细上手指南
├── RALPH.md_TEMPLATE.md               # 任务状态文件模板
├── config_template.yaml               # 配置模板（每次分析复制修改）
│
├── rounds/                             # 五轮标准指南
│   ├── 00_启动前检查清单.md
│   ├── 01_第一轮_基础数据核查.md
│   ├── 02_第二轮_交叉验证.md
│   ├── 03_第三轮_终审.md
│   ├── 04_第四轮_反向审计.md          # ← Fresh Context强制
│   └── 05_第五轮_整合验证.md
│
├── prompts/                            # Agent提示词模板库
│   ├── base/                           # 基础模板（所有Agent共享）
│   │   ├── system_prompt.md
│   │   ├── output_format.md
│   │   ├── completion_promise.md       # ← 完成承诺标准格式
│   │   ├── anti_bias_rules.md          # ← 防偏见规则
│   │   └── ralph_loop_instructions.md  # ← Ralph自纠正指令
│   ├── round1/                         # 第一轮提示词
│   ├── round2/                         # 第二轮提示词
│   ├── round3/                         # 第三轮提示词
│   └── round4/                         # 第四轮提示词（Fresh Context）
│
├── tools/                              # Python工具脚本
│   ├── generate_prompts.py             # 根据配置生成提示词
│   ├── calc_verifier.py                # 计算验证（客观验证器）
│   ├── gate_checker.py                 # 五道门控检查
│   ├── ralph_orchestrator.py           # RALPH.md状态管理
│   └── merge_reports.py                # 报告整合
│
└── lessons/                            # 经验教训库
    ├── 锂矿估值V4_V7_完整复盘.md
    └── ralph_loop_integration.md
```

---

## 关键概念

### RALPH.md（任务状态中心）

每个分析任务的核心状态文件。Agent不依赖对话上下文，而是读取此文件获取当前状态。

### 完成承诺（Completion Promise）

每个Agent输出必须包含 `<audit_complete>` 块，声明：
- 搜索次数（≥8）
- 计算验证结果
- 横向一致性检查结果
- 关键发现列表
- 完成承诺字符串（如 `AUDIT_COMPLETE`）

### 五道强制门控（Gate）

每轮完成后必须通过：
1. **搜索门控**：每个Agent搜索≥8次
2. **计算复现门控**：所有数值展示完整算式，Python验证
3. **横向一致性门控**：任何修正跨公司同步检查
4. **年报数据源门控**：关键假设有年报/公告原文支撑
5. **红队质疑门控**：红队提交质疑报告

任何门控失败 → 触发Ralph自纠正循环（current_iteration++，若<max_iterations则重试）。

### max-iterations 分层

```yaml
per_agent_per_round: 5    # 单Agent单任务最多5次自纠正
per_round_total: 20       # 一轮所有Agent迭代总和上限
global_total: 80          # 整个复核流程硬上限
reflect_every: 2          # 每2次迭代强制Agent反思
```

---

## 使用示例

### 示例：锂矿估值模型复核

```bash
# 1. 配置
cp config_template.yaml 锂矿复核_20260520.yaml
# 编辑：填写中矿/天齐/盛新的业务板块、关键假设

# 2. 生成提示词
python tools/generate_prompts.py --config 锂矿复核_20260520.yaml

# 3. Round 1（在Kimi Code CLI中）
# 复制 prompts/generated/round1/*.md 中的提示词
# 并行启动4个Agent

# 4. 门控检查
python tools/gate_checker.py --round 1
# 输出：Gate 1 ✅ Gate 2 ✅ Gate 3 ❌（天齐未同步检查）
# → 天齐Agent自动进入迭代2

# 5. Round 2-5...

# 6. 整合报告
python tools/merge_reports.py --config 锂矿复核_20260520.yaml
```

---

## 防偏见机制清单

- [ ] **红队Agent**：每轮1个专门找茬的Agent
- [ ] **Fresh Context第四轮**：反向审计强制新会话
- [ ] **reflect_every**：每2次迭代强制自我质疑
- [ ] **横向一致性**：修正必须跨公司同步
- [ ] **年报优先**：关键假设必须有年报原文
- [ ] **计算复现**：所有数值展示完整算式
- [ ] **完成承诺**：Agent不能自我判断完成

---

## 版本历史

| 版本 | 日期 | 说明 |
|------|------|------|
| V1.0 | 2026-05-20 | 基础四轮分工 |
| V2.0 | 2026-05-20 | 增加五道强制门控 + 红队Agent + 用户介入点 |
| **V3.0** | **2026-05-20** | **融合Ralph Loop：RALPH.md状态中心 + 完成承诺 + max-iterations + Fresh Context** |

---

**本工作流基于本次锂矿估值9Agent+4轮+60+次搜索的实战经验固化而成。**
