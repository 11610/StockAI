# 推理与错误日志策略

## 事实

- stock_picker 与 stock_reviewer 运行时会把关键推理节点写入 .github/process/log/stock_decision_traces/{analysis_date}.jsonl。
- 运行期错误事件写入 .github/process/log/errors/error_events.jsonl，累计计数写入 .github/process/log/errors/error_registry.json。
- 同一错误键累计达到 3 次及以上后，固定处理流程会被提炼到 .github/process/summary/repeated-error-playbook.md。

## 结论

- 日后复盘个股筛选与审核时，优先看当日 trace log，而不是只看最终日报文本。
- 如果某类错误已经进入 repeated-error-playbook，后续 Agent 必须优先执行手册里的固定流程，不再重复原失败路径。

## 索引

- 运行助手：agent_runtime/analysis_logging.py
- 选股入口：agent_runtime/stock_picker/service.py
- 审核入口：agent_runtime/stock_reviewer/service.py
- 当前手册：summary/repeated-error-playbook.md