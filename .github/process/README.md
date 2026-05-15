# 过程文件目录

本目录提供一套轻量的过程文件机制，目标是让新会话优先读到浓缩后的过程事实，而不是长摘要或整段原始日志。

## 读取顺序

1. 先读 current.md
2. 再读 summary/ 下与当前主题直接相关的卡片
3. 只有 current 或 summary 明确指向时，才回读 log/
4. tmp/ 只在当前任务仍在进行时读取

## 目录分工

- current.md：当前状态总览，只保留最新有效结论与回读索引
- summary/：短事实、短结论、短索引卡片
- log/：时间线式轻量日志
- log/stock_decision_traces/：stock_picker / stock_reviewer 自动写入的结构化推理日志
- log/errors/：运行期错误事件与累计计数
- tmp/：进行中任务的临时区
- RULES.md：写法约束、清理规则、升级路径

## 使用原则

- 不写大段会议纪要式摘要
- 不把终端原始长输出直接塞进 summary 或 log
- 运行脚本自动生成的推理日志与错误日志允许使用 jsonl/json 结构，但 summary 只保留索引与稳定结论
- 一个主题优先只保留一张当前有效 summary 卡片
- tmp 完成后必须升格为 summary、记录为 log，或直接删除