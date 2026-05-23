# RALPH Q3 状态中心模板

**用途**: 记录Q3多轮深度分析工作流的完整状态
**版本**: v1.0

---

## 一、工作流标识

```yaml
workflow: q3_deep
stock_name: {标的名称}
stock_code: {标的代码}
sector: {所属板块}
date: {日期}
status: {进行中/已完成/已回退}
```

---

## 二、轮次状态记录

### R0: 数据搜集

```yaml
round: R0
agent: 数据搜集Agent
status: {已完成/进行中/失败}
output: q3_{stock}_R0_原始数据包.md
quality_gate:
  searches: N/5
  sources: N/2
  l3_checks: N/5
  self_check_passed: true/false
issues: []
```

### R1: 首轮估值

```yaml
round: R1
agent: 估值Agent
status: {已完成/进行中/失败}
output: q3_{stock}_R1.md
quality_gate:
  mandatory_sections: N/9
  step_5_1_complete: true/false
  formula_complete: true/false
  self_check_passed: true/false
issues: []
```

### R2: 深度核查

```yaml
round: R2
agents:
  - id: A
    name: 财务数据核查
    status: {已完成/进行中/失败}
    output: R2_AgentA_{stock}_财务核查报告.md
    searches: N/8
    fatal_issues: N
    major_issues: N
    general_issues: N
  - id: B
    name: 重复计算检查
    status: {已完成/进行中/失败}
    output: R2_AgentB_{stock}_重复计算检查报告.md
    duplicate_found: true/false
    impact_amount: N亿
  - id: C
    name: 红队
    status: {已完成/进行中/失败}
    output: R2_AgentC_{stock}_红队质疑报告.md
    reverse_evidence: N/3
    fatal_flaws: N
    can_overturn: true/false
  - id: D
    name: 供应链审计
    status: {已完成/进行中/失败}
    output: R2_AgentD_{stock}_供应链审计报告.md
    bom_complete: true/false
    bottleneck_verified: true/false
    tier_migration_verified: true/false
issues: []
```

### R3: 估值修正

```yaml
round: R3
agent: 修正Agent
status: {已完成/进行中/失败}
output: q3_{stock}_R3.md
quality_gate:
  fatal_fixed: true/false
  major_fixed: true/false
  diff_table_complete: true/false
  consistency_check: true/false
changes:
  - metric: 预测净利润Y1
    r1_value: N
    r3_value: N
    change_pct: N%
    reason: ...
  - metric: 目标价
    r1_value: N
    r3_value: N
    change_pct: N%
    reason: ...
valuation_model:
  source: {local_vX.Y/new_derivation/na}
  incompatible_items: []
issues: []
```

### R4: Python验算

```yaml
round: R4
script: tools/q3_calc_verifier.py
status: {已完成/跳过/失败}
output: q3_{stock}_R4_Python验算.md
quality_gate:
  all_passed: true/false
  failed_items: []
issues: []
```

---

## 三、回退决策记录

```yaml
rollback_decision: {无回退/R2→R1/R3→R1/R4→R3}
rollback_reason: ...
rollback_trigger: {致命问题未修正/自洽性检查失败/验算未通过}
```

---

## 四、最终产物

```yaml
final_output: q3_{stock}_R3.md
product_contract:
  version: v2.0
  fields:
    date: YYYY-MM-DD
    recommended_stocks:
      - name: {stock}
        code: {code}
        recommendation: 买入/观望/排除
        trading_elements: {...}
        valuation_model_source: {local/new_derivation/na}
        model_version: {X.Y}
        governance_discount_applied: true/false
        governance_discount_rate: N%
        macro_adjustment_applied: true/false
        macro_adjustment_factor: N%
        profit_forecast:
          y1_net_profit: N亿
          formula_completeness: true/false
    q1_assumptions_passed: [Q1-A1, Q1-A2, ...]
```

---

## 五、问题追踪

```yaml
open_issues:
  - id: ISSUE-001
    round: R2-AgentC
    severity: fatal/major/general
    description: ...
    status: open/resolved/wontfix
    resolution: ...

resolved_issues:
  - id: ISSUE-002
    round: R2-AgentA
    severity: major
    description: ...
    resolution: R3已修正
```

---

## 六、执行证据汇总

```
---
Q3多轮深度分析执行汇总:
- 总耗时: N小时
- 总Agent调用: N次
- 总搜索次数: N次
- 致命问题: N个（已修正N个）
- 重大问题: N个（已修正N个）
- 一般问题: N个（已修正N个）
- 回退次数: N次
- 最终审计层级: A/B/C/D
---
```
