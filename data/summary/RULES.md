# 过程文件规则

## 目标

在不压爆上下文的前提下，保留足够多的过程信息，让新会话既能快速进入状态，也能按索引回读关键历史。

---

## 目录结构总览

```
data/
  products/                    # 最终产物（按日期命名，覆盖式）
    macro_YYYY-MM-DD.json
    sector_YYYY-MM-DD.json
    stock_YYYY-MM-DD.json
    review_YYYY-MM-DD.json
    backtest_YYYY-MM-DD.json

  tmp/
    runs/                      # 运行隔离目录（每次运行独立子目录）
      {task_name}_{HHMMSS}_{rand}/
        macro/
        sector/
        stock/
        review/
        backtest/
    # 根目录保留少量跨运行共享临时文件

  indicators/                  # 指标数据仓库（按类型+日期隔离，支持一致性审核）
    {indicator_type}/          # 如: macro_cpi, macro_ppi, stock_hist, index_hist, sector_flow, margin
      {YYYY-MM-DD}/            # 数据日期（不是运行日期）
        {indicator_key}.json   # 具体指标数据文件
        _audit.log             # 一致性审核日志

  logs/
    stock_decision_traces/     # 推理日志
    errors/                    # 错误事件与注册表

  summary/                     # 稳定结论卡片
    current.md                 # 当前有效状态索引
    repeated-error-playbook.md # 重复错误处理手册
```

---

## 五类文件的写法

### 1. products/ — 最终产物

- **覆盖式写入**：同一天同一类型的产物直接覆盖，始终只保留最新版本
- **命名规范**：`{agent_type}_{YYYY-MM-DD}.json`
- **必须包含字段**：`analysis_date`、`agent`、`stage`、核心数据数组、`data_gaps`
- **禁止**：不要在产物中写入运行ID或临时路径，产物应该是自包含的

### 2. tmp/runs/{run_id}/ — 运行隔离中间产物

- **运行隔离**：每次运行生成唯一 `run_id = {task_name}_{HHMMSS}_{4位hex}`
- **写入方式**：使用 `context.write_run_tmp(filename, content)` 自动写入隔离目录
- **用途**：子agent产物、运行期中间数据、不需要跨运行共享的文件
- **生命周期**：运行结束后保留24小时，供调试和审计，之后自动清理
- **禁止**：不要把需要跨运行共享的数据放在这里

### 3. indicators/ — 指标数据仓库

- **跨运行共享**：同一天同一个指标的数据全局共享，避免重复获取
- **目录结构**：`data/indicators/{indicator_type}/{data_date}/{indicator_key}.json`
- **文件格式**：
  ```json
  {
    "data": { ... },           // 指标数据本身
    "meta": {
      "source": "akshare.stock_zh_a_hist",
      "is_realtime": false,    // true=实时数据，跳过一致性审核
      "fetched_at": "2026-05-12T14:30:00",
      "run_id": "stock_picker_143000_a1b2",
      "task_name": "stock_picker",
      "data_hash": "a1b2c3d4..."   // 数据稳定哈希
    }
  }
  ```
- **一致性审核**：
  - 非实时指标在不同运行中被获取时，自动对比 `data_hash`
  - 如果 hash 不一致 → 记录到 `_audit.log`，标注 `[缓存差异]`
  - 实时指标（`is_realtime=true`）→ 跳过一致性审核
- **使用方法**：
  - 写入：`context.write_indicator(type, date, key, data, source, is_realtime=False)`
  - 读取：`context.read_indicator(type, date, key, audit=True)` → 返回 (data, audit_report)

### 4. logs/ — 日志

- `log/stock_decision_traces/*.jsonl`：允许由运行脚本自动写入结构化推理节点，但不要落完整 DataFrame 或超长原始文本
- `log/errors/error_events.jsonl` 与 `log/errors/error_registry.json`：用于累计错误模式；同一错误键达到 3 次后，必须升格到 `summary/repeated-error-playbook.md`

### 5. summary/ — 稳定结论

- 每张卡片只写同一主题
- 优先记录短事实、短结论、短索引
- 不写长推理，不贴大段原始输出

推荐结构：
- 事实：已经确认的仓库现实或行为现实
- 结论：已经做出的决定或已验证的判断
- 索引：如需深挖，应该回看哪份 log 或哪个脚本

---

## 清理规则

1. 同一主题优先只保留一张当前有效 summary 卡片。
2. 旧 summary 被新 summary 覆盖后，应合并事实或删除过时判断。
3. 没有被 current 或 summary 引用的旧 log，定期删除。
4. 重复错误处理手册一旦形成固定流程，应保留为当前有效 summary，直到流程被明确替换。
5. tmp/runs/ 中的运行隔离目录保留 **24小时**，之后自动清理。
6. indicators/ 中的指标数据保留 **30天**，之后自动清理（历史数据可长期保留）。
7. current.md 始终只保留一个，不允许并列 latest、current、current_v2 等副本。

---

## 升级路径

1. 任务进行中：写入 tmp/runs/{run_id}/
2. 形成稳定判断：提炼到 summary/
3. 需要保留过程节点：补充到 log/
4. 跨运行共享的数据：写入 indicators/
5. 最终交付物：写入 products/
6. 当前仍然有效：登记到 current.md

---

## 中间产物隔离规则（核心原则）

### 为什么要隔离？

- **避免污染**：不同运行（如调试运行 vs 正式运行）的中间产物互不干扰
- **便于审计**：每个运行的完整中间状态可追溯
- **支持并行**：多个运行同时进行时，中间产物不会冲突

### 使用指南

| 场景 | 应该使用 | 不应该使用 |
|------|---------|-----------|
| 子agent产物 | `write_run_tmp()` | `write_tmp()` 根目录 |
| 个股历史行情 | `write_indicator("stock_hist", ...)` | `write_run_tmp()` |
| 宏观CPI数据 | `write_indicator("macro_cpi", ...)` | `write_tmp()` 根目录 |
| 最终分析结论 | `write_product()` | `write_run_tmp()` |
| 跨运行共享配置 | `write_tmp()` 根目录 | `write_run_tmp()` |

### 一致性审核示例

当同一天同一股票被多次获取历史行情时：

```
运行A (14:00): 获取 000001 历史行情 → 写入 indicators/stock_hist/2026-05-12/000001.json
运行B (16:00): 再次获取 000001 历史行情 → 对比 hash
  - hash 一致 → 复用缓存，标注 [缓存一致]
  - hash 不一致 → 记录 _audit.log，标注 [缓存差异]，以最新为准
```

实时数据（如盘中价格）标记 `is_realtime=true`，跳过一致性审核。
