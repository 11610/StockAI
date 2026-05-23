# Q4 Stage 5: 整合验证（Python自动化）

> **目标**：Python自动化整合Q1-Q4所有输出，进行全局计算验证、横向一致性最终扫描，生成统一格式的审计补丁。
>
> **不是人工Agent轮次**——全部是Python脚本自动化执行。
>
> **审计类型**: Q4完整审计（5轮+5门控）Stage 5/5

---

## 自动化步骤

### Step 1: 读取所有输入

```python
# ralph_orchestrator.py
ralph = read_ralph_md("data/ralph/{日期}_RALPH.md")
q1_output = read_report("报告/{日期}/指数方向预测_{日期}_五维融合深度分析.md")
q2_output = read_report("报告/{日期}/板块分析_{日期}_五维评分.md")
q3_output = read_report("报告/{日期}/个股深度筛选与推荐_{日期}.md")
q4_stage2 = read_report("报告/{日期}/个股风险审核报告_{日期}.md")
q4_stage4 = read_report("多轮复核工作流/outputs/q4_stage4/agentA_output.md")  # Fresh Context输出
```

### Step 2: 全局计算验证

```python
# calc_verifier.py 全局模式
calc_report = verify_all_calculations(
    q3_original=q3_output,
    q3_round1=round1_outputs,
    q3_round2=round2_outputs,
    q3_round3=round3_outputs,
    q4_stage4=q4_stage4,
)
```

**验证内容**：
- [ ] Q3原文中每个利润预测的计算是否正确
- [ ] 各轮审计修正后的计算是否正确
- [ ] Stage 4 Fresh Context的复现计算是否正确
- [ ] 各标的估值之和是否等于板块总估值
- [ ] 风险折扣的复合计算是否正确

### Step 3: 横向一致性最终扫描

```python
# gate_checker_v5.py --final
cross_report = final_cross_company_check(
    all_outputs=[q1, q2, q3, q4],
    ralph=ralph,
)
```

**扫描内容**：
- [ ] 同一假设在不同标的上是否一致处理
- [ ] 同一参数在不同标的上是否一致标注税态
- [ ] 同一方法论在不同标的上是否一致应用
- [ ] Stage 4发现的"选择性执法"是否已记录
- [ ] Q1假设与Q3个股逻辑是否一致
- [ ] Q2推荐板块与Q3入选标的是否一致

### Step 4: 发现等级汇总

```python
# 自动提取所有Agent输出中的"关键发现"表格
findings = extract_all_findings([
    q3_round1, q3_round2, q3_round3,
    q4_stage1, q4_stage2, q4_stage3, q4_stage4
])

fatal = [f for f in findings if f.level == "致命"]
major = [f for f in findings if f.level == "重大"]
important = [f for f in findings if f.level == "重要"]
minor = [f for f in findings if f.level == "一般"]
```

### Step 5: 增量补丁生成

```python
# patch_generator.py
patch = generate_patch(
    audit_findings=findings,
    target_doc="报告/{日期}/个股深度筛选与推荐_{日期}.md",
    q_stage="Q4",
    source_audit="Q4 Stage 1-5 完整审计",
)
```

### Step 6: 更新RALPH.md

```python
# ralph_orchestrator.py update
update_ralph_audit_status(
    ralph_path="data/ralph/{日期}_RALPH.md",
    q_stage="Q4",
    rounds_completed=5,
    gates_passed=[1,2,3,4,5],
    findings=findings,
    patch_file="报告/{日期}/patches/Q4_patch_{日期}.md",
)
```

---

## 输出产物

| 产物 | 路径 | 说明 |
|------|------|------|
| Q4审计补丁 | `报告/{日期}/patches/Q4_patch_{日期}.md` | 供总指挥审核 |
| 计算验证报告 | `报告/{日期}/多轮复核产物/q4_calc_verification.md` | 全局验算结果 |
| 门控汇总报告 | `报告/{日期}/多轮复核产物/q4_gate_summary.md` | 五道门控状态 |
| 发现汇总表 | `报告/{日期}/多轮复核产物/q4_findings_summary.md` | 按等级分类的发现 |
| 更新后的RALPH.md | `data/ralph/{日期}_RALPH.md` | audit.Q4节点更新 |

---

## 快速回退机制（Stage 5后）

```
Stage 5完成后
    ↓
检查颠覆性错误？
    ├── 有致命错误 → 审计未通过
    │                  → 不发布推荐，仅发布市场综述
    │                  → 错误记入 lessons/
    │
    ├── 有重大错误 → 审计降级
    │                  → 仅发布通过审计的标的
    │                  → 淘汰标的写入"被淘汰原因"
    │
    ├── 有重要问题 → 审计通过但有警告
    │                  → 发布时附带风险提示
    │
    └── 无问题 → 审计通过
                     → 正常发布
```

---

## 质量检查清单

- [ ] 所有致命问题已解决或有明确处理方案
- [ ] 所有颠覆性错误已确认或已标记为争议
- [ ] 计算验证报告无未解决的不一致
- [ ] 横向一致性最终扫描无遗漏
- [ ] 增量补丁已生成并待审核
- [ ] RALPH.md audit.Q4节点已更新
