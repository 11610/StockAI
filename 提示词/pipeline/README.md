# StockAI Pipeline Prompt 模板库

> **版本**: 2.0
> **更新日期**: 2026-05-22
> **用途**: Q1-Q5投资分析体系的标准化Prompt模板

---

## 目录结构

```
提示词/pipeline/
├── README.md                          # 本文件
├── system/
│   └── 01_总指挥角色定义.md            # 总指挥角色、原则、决策权限
├── q1/
│   └── MASTER_Q1_宏观方向预测.md        # Tier 1-4 完整Prompt
├── q2/
│   └── MASTER_Q2_板块分析.md           # Chapter 1-8 完整Prompt (ch4含5子章节)
├── q3/
│   └── MASTER_Q3_个股筛选.md           # Step 0-9 完整Prompt (含Step 5.1)
├── q4/
│   └── MASTER_Q4_风险审核.md           # Tier 1-3 完整Prompt (Tier2按股票)
└── audit/
    └── gate_runner.md                 # 质量门控运行器Prompt
```

---

## 使用方式

### 1. 总指挥启动指令

总指挥在启动每个阶段时，按以下格式下发指令：

```
[指令] 启动 {阶段} {Tier/Chapter/Step}
[模板版本] V{X.Y}
[风险等级] LOW/MEDIUM/HIGH
[上游产物] {文件路径}
[截止时间] {时间}
[Prompt文件] 提示词/pipeline/{阶段}/MASTER_{阶段}_*.md
```

### 2. Agent生成流程

Agent读取对应Prompt文件后：
1. 确认输入数据可用
2. 按Prompt中的输出格式生成内容
3. 保存到 `data/progress/{qN}/` 目录
4. 等待门控检查

### 3. 门控检查流程

```bash
# 分部分检查
python 审计/quality_gates/{gate_script}.py {文件路径} {分部分参数}

# 示例
python 审计/quality_gates/quality_gate.py data/progress/q1/tier1.md --tier 1
python 审计/quality_gates/q3_stock_gate_v2.py data/progress/q3/step3.md --step "Step 3"
python 审计/quality_gates/q4_review_gate_v2.py data/progress/q4/tier2_601138.md --tier tier2 --stock 601138
```

### 4. 合并与交付

全部部分PASS后：
```bash
# 合并
python tools/incremental_{qN}_pipeline.py --date {DATE} --merge-only

# 完整门控
python 审计/quality_gates/{gate_script}.py 报告/{DATE}/{报告文件名}.md

# Git提交（pre-commit hook自动触发门控）
git add 报告/{DATE}/
git commit -m "[{DATE}] {阶段}报告生成"
```

---

## Prompt模板标准化结构

每个Prompt模板包含以下固定章节：

```markdown
---
stage: Q{N}
version: X.Y
total_tiers/steps/chapters: N
gate_script: 审计/quality_gates/xxx.py
gate_params: "--参数"
output_dir: data/progress/q{N}/
final_report: 报告/{DATE}/xxx.md
upstream: 上游产物说明
---

# 标题

## 角色定义
## 输入数据
## 输出格式要求
## 禁止项
## 审核标准
## 输出文件
```

---

## 完整执行手册

详见: `执行/Q1-Q5_完整执行手册_v2.0.md`

---

## Hook机制审计报告

详见: `配置/hook审计/分部分生成与门控Hook机制审计报告.md`

---

*版本: 2.0*
*创建日期: 2026-05-22*
