# Race Condition 修复


# Race Condition 根因分析

## 问题
Step 4 审核被跳过，因为 wait_for_product 在 stock_picker 写入空壳产物时就判定完成。

## 根因
validate_product() 只检查 BASE_SCHEMA 的 required 字段，不检查 schema-specific 内容字段。

## 修复
1. 各 schema 增加 required: [output/sectors/stocks/decisions/status]
2. validate_product() 增加空数组拒绝逻辑
3. orchestrator build_snapshot_from_products() 修复 action 路径映射


---

- 来源 tmp: 2026-05-12_race_condition_analysis.md
- 升格时间: 2026-05-12T12:57:03.823691
