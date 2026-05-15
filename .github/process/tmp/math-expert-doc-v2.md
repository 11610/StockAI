# tmp:数学建模专家文档补全 v2

- 创建日期:2026-05-09
- 任务:重做 stock-math-model-expert 文档补全(v1 因质量问题被用户要求重做)
- 蓝本:`金融分析知识库/factor_mining_system_review_v4_formula_guide.md`(LaTeX + 章节流程清晰)
- 同步对象:
  - Copilot:`.github/agents/stock-math-model-expert.agent.md`(保留 frontmatter)
  - Kimi:`.kimi/prompts/stock-math-model-expert.md`(纯正文)
- Agent Teams 策略:用 `Agent` 工具派遣 `general-purpose` 独立子进程做"宏观分析师",不再角色扮演

## 进度

- [x] 起 tmp 卡片
- [x] 设计文档结构(目录纲要,13 节)
- [x] Kimi 主稿第 1 批 §1-§5 完成(角色/总体结构/符号表/审核流程/样本承载)
- [x] Kimi 主稿第 2 批 §6-§7 完成(输入任务类型/四大审核标准)
- [ ] Kimi 主稿第 3 批 §8-§13(异常分流/输出契约/讨论立场/示例/阅读建议/总结)
- [ ] 派遣 general-purpose 子进程做宏观分析师视角的独立质疑
- [ ] 数学专家主进程逐条回应+修订
- [ ] 同步落盘 Copilot 版(.github/agents/stock-math-model-expert.agent.md,保留 frontmatter)
- [ ] 验证两版正文一致(diff)

## 当前阻塞

无。

## 下一步

设计文档结构(对照 formula guide 的章节模式)。
