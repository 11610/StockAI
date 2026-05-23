# 分部分生成与门控Hook机制审计报告

> **审计日期**: 2026-05-22
> **审计范围**: Q1-Q5全链条增量生成流水线 + pre-commit hook + 质量门控脚本
> **审计结论**: 机制基本成立，Q5缺增量流水线，Q5门控缺--tier参数，prompt模板库需补充

---

## 一、架构总览

```
┌─────────────────────────────────────────────────────────────────┐
│                        总指挥 (人类/AI)                           │
│                    启动增量流水线 / 下发指令                        │
└─────────────────────────────┬───────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    增量生成流水线 (Python)                         │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ │
│  │ Q1 4Tier │→│ Q2 7Chap │→│ Q3 11Step│→│ Q4 3Tier │→│ Q5 8Tier │ │
│  │ +子Tier  │ │ +5子Chap │ │ +Step5.1 │ │ +按股票  │ │ (缺)     │ │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘ │
│       │            │            │            │            │       │
│       └────────────┴────────────┴────────────┴────────────┘       │
│                              │                                    │
│                              ▼                                    │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │ 每部分生成后 → 自动运行门控 → PASS继续 / FAIL重写该部分    │   │
│  │ 断点保存在 data/progress/{qN}/q{N}_status.json           │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Git Pre-commit Hook                         │
│  提交前自动检测暂存区报告 → 运行run_quality_gates.py → 阻止/放行  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      质量门控脚本层                               │
│  quality_gate.py  q2_sector_gate.py  q3_stock_gate_v2.py         │
│  q4_review_gate_v2.py                                            │
│  (各支持 --tier/--chapter/--step/--stock 分部分检查)              │
└─────────────────────────────────────────────────────────────────┘
```

---

## 二、各组件审计详情

### 2.1 Pre-commit Hook

| 属性 | 状态 | 详情 |
|------|------|------|
| **文件** | `.git/hooks/pre-commit` | Python脚本 ✅ |
| **触发时机** | `git commit` 前自动执行 | ✅ |
| **检测范围** | 暂存区 `.md` 文件且路径含"报告" | ✅ |
| **门控调用** | 调用 `tools/run_quality_gates.py` | ✅ |
| **阻止机制** | 任一FAIL则 `sys.exit(1)` 阻止commit | ✅ |
| **编码处理** | 已解决Windows GBK中文路径问题 | ✅ |
| **强制提交** | `git commit --no-verify` 可绕过 | ⚠️ 有绕过路径 |

**审计结论**: ✅ 成立。Python脚本形式解决了bash的编码问题，检测逻辑正确。

### 2.2 增量生成流水线

| 阶段 | 脚本 | 分部分粒度 | 断点续传 | 强制重生成 | 合并 | 状态 |
|------|------|-----------|---------|-----------|------|------|
| **Q1** | `incremental_q1_pipeline.py` | 4 Tiers | ✅ | `--regen-tier` | ✅ | ✅ 完成 |
| **Q2** | `incremental_q2_pipeline.py` | 7 Chapters + ch4的5子章节 | ✅ | `--regen-chapter` | ✅ | ✅ 完成 |
| **Q3** | `incremental_q3_pipeline.py` | 11 Steps (0-9含5.1) | ✅ | `--regen-step` | ✅ | ✅ 完成 |
| **Q4** | `incremental_q4_pipeline.py` | 3 Tiers (Tier2按股票) | ✅ | `--regen-tier --stock` | ✅ | ✅ 完成 |
| **Q5** | (无) | (无) | ❌ | ❌ | ❌ | ❌ **缺失** |

**审计结论**: Q1-Q4流水线完整。Q5缺失，需补充。

### 2.3 质量门控脚本

| 阶段 | 脚本 | 完整报告检查 | 分部分检查 | 参数 | 状态 |
|------|------|------------|-----------|------|------|
| **Q1** | `quality_gate.py` | ✅ 21项 | ✅ `--tier 1/2/3/4` | 4 tiers | ✅ |
| **Q2** | `q2_sector_gate.py` | ✅ 10项 | ✅ `--chapter ch1-ch8` + 子章节 | 12种 | ✅ |
| **Q3** | `q3_stock_gate_v2.py` | ✅ 24项 | ✅ `--step "Step X"` | 11 steps | ✅ |
| **Q4** | `q4_review_gate_v2.py` | ✅ 24项 | ✅ `--tier tier1/2/3` + `--stock` | 3 tiers | ✅ |
**审计结论**: Q1-Q4门控支持分部分检查。

### 2.4 自动类型识别

| 组件 | 文件 | 识别逻辑 | 状态 |
|------|------|---------|------|
| `run_quality_gates.py` | 工具脚本 | 文件名关键词匹配 | ✅ |
| Q4优先于Q3 | 已修复 | "风险"关键词不误匹配Q3 | ✅ |
| Q1参数传递 | 已修复 | `--q-stage Q1 --report` | ✅ |

**审计结论**: ✅ 自动识别逻辑正确，已知bug已修复。

### 2.5 Prompt模板库

| 位置 | 内容 | 状态 |
|------|------|------|
| `多轮复核工作流/prompts/` | 多轮复核专用prompt（base/q1-q5/round1-4） | ✅ 存在但分散 |
| `提示词/v5_audit/` | Fresh Context反向审计prompt | ✅ 存在 |
| `提示词/嵌入式审计执行指南.md` | 总指挥执行指南 | ✅ 存在 |
| `提示词/pipeline/` | **标准化流水线prompt（本报告新建）** | ❌ **新建中** |

**审计结论**: 现有prompt分散在多个目录，缺少统一的流水线级prompt模板库。

---

## 三、Hook机制完整性矩阵

| 检查项 | Q1 | Q2 | Q3 | Q4 | Q5 | 整体 |
|--------|----|----|----|----|----|------|
| 增量流水线脚本 | ✅ | ✅ | ✅ | ✅ | ❌ | 4/5 |
| 门控分部分检查 | ✅ | ✅ | ✅ | ✅ | ❌ | 4/5 |
| pre-commit拦截 | ✅ | ✅ | ✅ | ✅ | ✅ | 5/5 |
| 断点续传(status.json) | ✅ | ✅ | ✅ | ✅ | — | 4/4 |
| 强制重生成参数 | ✅ | ✅ | ✅ | ✅ | ❌ | 4/5 |
| 自动合并 | ✅ | ✅ | ✅ | ✅ | ❌ | 4/5 |
| 标准化prompt模板 | ❌ | ❌ | ❌ | ❌ | ❌ | 0/5 |

---

## 四、发现的问题与修复计划

### P0: Q5增量流水线缺失

**影响**: Q5无法分部分生成和审核
**修复**: 创建 `tools/incremental_q5_pipeline.py`
**依赖**: Q5门控需先支持 `--tier` 参数

### P2: 缺少标准化prompt模板库

**影响**: 每次生成报告时prompt不统一，质量波动大
**修复**: 创建 `提示词/pipeline/` 目录体系

### P3: pre-commit可绕过

**影响**: `--no-verify` 可跳过质量检查
**建议**: 在CI/CD层面增加二次检查（GitHub Actions），但本地开发允许绕过是合理的

---

## 五、Hook机制执行流程（完整版）

```
Phase 1: 总指挥启动
  ↓
Phase 2: Q1增量生成
  ├─ Tier 1 (数据基座) → gate --tier 1 → PASS?
  ├─ Tier 2 (五维框架) → gate --tier 2 → PASS?
  ├─ Tier 3 (V5.1审计) → gate --tier 3 → PASS?
  ├─ Tier 4 (支撑压力) → gate --tier 4 → PASS?
  └─ 合并 → data/progress/q1/ → 完整报告
  ↓
Phase 3: Q2增量生成
  ├─ ch1 (宏观经济) → gate --chapter ch1 → PASS?
  ├─ ch2 (方法论) → gate --chapter ch2 → PASS?
  ├─ ch3 (候选名单) → gate --chapter ch3 → PASS?
  ├─ ch4 (板块深度)
  │   ├─ ch4_data → PASS?
  │   ├─ ch4_five → PASS?
  │   ├─ ch4_theory → PASS?
  │   ├─ ch4_sustain → PASS?
  │   └─ ch4_supply → PASS?
  ├─ ch5-ch8 → 逐个PASS?
  └─ 合并 → 完整报告
  ↓
Phase 4: Q3增量生成
  ├─ Step 0 (供应链) → gate --step "Step 0" → PASS?
  ├─ Step 1 (技术面) → gate --step "Step 1" → PASS?
  ├─ ...Step 2-9 → 逐个PASS?
  └─ 合并 → 完整报告
  ↓
Phase 5: Q4增量生成
  ├─ Tier 1 (Stage1) → gate --tier tier1 → PASS?
  ├─ Tier 2 (Stage2)
  │   ├─ stock 601138 → gate --tier tier2 --stock 601138 → PASS?
  │   ├─ stock 002594 → gate --tier tier2 --stock 002594 → PASS?
  │   └─ ...每只股票 → PASS?
  ├─ Tier 3 (Stage3+4) → gate --tier tier3 → PASS?
  └─ 合并 → 完整报告
  ↓
Phase 6: Q5增量生成 [缺失]
  ├─ Tier 1 (全链条回顾) → gate --tier tier1 → PASS?
  ├─ Tier 2A (Q1回测) → gate --tier tier2a → PASS?
  ├─ Tier 2B (Q2回测) → gate --tier tier2b → PASS?
  ├─ Tier 2C (Q3回测) → gate --tier tier2c → PASS?
  ├─ Tier 2D (Q4回测) → gate --tier tier2d → PASS?
  ├─ Tier 3-8 → 逐个PASS?
  └─ 合并 → 完整报告
  ↓
Phase 7: Git提交
  ├─ git add 报告/2026-05-22/*.md
  ├─ git commit → pre-commit hook触发
  │   └─ run_quality_gates.py → 自动识别类型 → 运行对应门控
  │       └─ PASS? → 允许commit / FAIL? → 阻止commit
  └─ 如需强制提交: git commit --no-verify
```

---

## 六、修复优先级

| 优先级 | 问题 | 预计工时 | 依赖 |
|--------|------|---------|------|
| **P0** | Q5增量流水线 | 2h | Q5门控--tier |
| **P1** | Q5门控--tier支持 | 1h | 无 |
| **P2** | 标准化prompt模板库 | 4h | 无 |
| **P3** | GitHub Actions二次检查 | 1h | 无 |

---

*审计完成。下一步: 实施P0-P2修复。*
