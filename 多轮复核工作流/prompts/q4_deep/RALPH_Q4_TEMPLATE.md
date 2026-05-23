# RALPH Q4 状态中心模板

**用途**: 记录Q4多轮深度复核工作流的完整状态
**版本**: v1.0

---

## 一、工作流标识

```yaml
workflow: q4_deep
stock_name: {标的名称}
stock_code: {标的代码}
sector: {所属板块}
date: {日期}
status: {进行中/已完成/已回退}
```

---

## 二、轮次状态记录

### R1: 风险审核

```yaml
round: R1
agent: 风险审核Agent
status: {已完成/进行中/失败}
output: q4_{stock}_R1_风险审核.md
quality_gate:
  stage1_passed: true/false
  stage2_modules: N/8
  stage3_gates: {N/5}
  h5_triggered: true/false
  f1f6_score: N/60
  governance_discount_rate: N%
audit_tier: {A/B/C/D}
issues: []
```

### R2: 估值复核

```yaml
round: R2
agents:
  - id: valuation_review
    name: 估值复核
    status: {已完成/进行中/失败}
    output: q4_{stock}_R2_估值复核.md
    q3_vs_q4_diff: N%
    diff_conclusion: {一致/微小/显著}
  - id: model_audit
    name: 估值模型审核
    status: {已完成/进行中/失败}
    output: 模型适配审核报告/新模型审核报告
    checklist_passed: N/14
    model_exists: true/false
    model_version: {X.Y}
    direction_stability: {stable/unstable/unknown}
    brier_score: N
issues: []
```

### R3: 整合终审

```yaml
round: R3
agent: Fresh Context终审Agent
status: {已完成/进行中/失败}
output: q4_{stock}_R3_整合终审.md
quality_gate:
  fatal_resolved: true/false
  disruptive_checked: true/false
  rollback_decision_logged: true/false
  fresh_context_concerns: N个
  patches_verified: N/7
final_decision:
  audit_tier: {A/B/C/D}
  publication_action: {正常发布/发布+风险提示/降级发布/不发布/延迟发布}
  reason: ...
model_update:
  action: {update/create/skip}
  old_version: {X.Y}
  new_version: {X.Y}
backtest_triggered: true/false
lessons_logged: true/false
issues: []
```

---

## 三、回退决策记录

```yaml
rollback_decision:
  from_tier: {初始审计层级}
  to_tier: {最终审计层级}
  reason: ...
  trigger: {致命问题未解决/颠覆性错误/模型审核未通过/其他}
  rejected_stocks:
    - name: ...
      code: ...
      reason: ...
```

---

## 四、最终产物

```yaml
final_output: q4_{stock}_R3_整合终审.md
product_contract:
  version: v2.0
  fields:
    date: YYYY-MM-DD
    final_recommendations:
      - name: {stock}
        code: {code}
        q3_recommendation: 买入/观望/排除
        q4_recommendation: 买入/条件通过/降级/排除
        stage1_passed: true/false
        stage2_passed: true/false
        stage3_gates_passed: N/5
        stage4_fresh_context: {通过/有条件通过/不通过}
        audit_tier: {A/B/C/D}
        model_audit_result:
          model_exists: true/false
          audit_passed: true/false
          corrections_applied: []
          brier_score: N
        position_limit: N%
        key_risks: []
        assumption_breaks: []
    rejected_stocks: []
    valuation_model_updates:
      - stock: {stock}
        code: {code}
        action: {update/create}
        old_version: {X.Y}
        new_version: {X.Y}
```

---

## 五、问题追踪

```yaml
open_issues: []
resolved_issues: []
```

---

## 六、执行证据汇总

```
---
Q4多轮深度复核执行汇总:
- 总耗时: N小时
- 总Agent调用: N次
- Stage1硬性淘汰: N个通过/N个淘汰
- Stage2逻辑审计: N个模块通过
- Stage3五道门控: N/5通过
- Fresh Context发现颠覆性错误: N个
- 审计层级分布: A:N B:N C:N D:N
- 估值模型更新: N个
- Lessons记录: N条
---
```
