# Agent 行为质量错误手册

- 本卡片记录 Agent **行为/输出层面**的反复错误(区别于运行期接口错误)。
- 每条记录包含:错误类型、症状、根因、固定流程、最近一次复发日期。
- 同一错误键累计 ≥ 3 次后固化到本卡片;后续 Agent 必须优先执行固定流程。

## agent_quality.skip_project_knowledge_before_writing

- 次数:1(首次记录,2026-05-09)
- 症状:在补全/重写文档前未阅读项目内既有蓝本(如 `金融分析知识库/factor_mining_system_review_v4_formula_guide.md`),导致风格、公式格式与项目其他文档不一致。
- 根因:跳过 `.github/AGENT_CONTEXT.md` 第 1 条"新会话默认按下面顺序读取"规则。
- 固定流程:
  1. **任何文档补全/重写任务前,先 Glob 项目内同主题文档**(关键词搜索 + 读取最相关 ≥ 1 篇)
  2. 对照参考蓝本,显式列出"参考风格的 5 个特征"(公式格式、章节结构、符号约定、长度尺度、读者导引)
  3. 写出文档大纲后,用同样的特征清单对照检查 ≥ 1 次再开始正文
- 影响:返工成本高、用户体感"质量差"。

## agent_quality.fake_multi_agent_via_role_play

- 次数:1(首次记录,2026-05-09)
- 症状:用户要求多 Agent 协作时,只在主 Agent 进程内"角色扮演"切换身份,质疑与回应都由同一个进程一次性写出,缺乏真实认知差异。
- 根因:未派遣 Claude Code `Agent` 工具的独立子进程(`subagent_type=general-purpose`)。
- 固定流程:
  1. 用户要求"多 Agent 协作 / 多轮辩论 / 跨角色审稿"时,**必须**通过 `Agent` 工具派遣独立子进程
  2. 每个子进程的 `prompt` 必须自包含(角色定义 + 任务边界 + 上下文)
  3. 主 Agent 只做协调与传消息,不替子进程产出内容
  4. 任务结束后在 `.github/process/log/` 留下子进程调用记录,便于回溯
- 影响:违反用户对"真正多 Agent 协作"的预期,讨论结果只是单一 Agent 的自反。

## agent_quality.formula_format_inconsistent_with_project

- 次数:1(首次记录,2026-05-09)
- 症状:在 Markdown 文档中用 UTF-8 数学符号(β、Σ、ε、≥、π)拼接公式,而项目蓝本统一使用 LaTeX(`$$...$$` 与 `$...$`)。
- 根因:未对照 `factor_mining_system_review_v4_formula_guide.md` 的公式格式规范。
- 固定流程:
  1. 项目内涉及数学公式的 Markdown 文档**统一使用 LaTeX**:行内 `$x_i$`、行间 `$$y_i = \beta_0 + \sum_{j=1}^p \beta_j x_{i,j} + \varepsilon_i$$`
  2. 不允许混用 UTF-8 符号与 LaTeX
  3. 写入前先确认目标渲染环境(VS Code Markdown Preview / GitHub / Obsidian)是否支持 LaTeX
- 影响:渲染失败、阅读体验差、与项目其他文档风格断裂。

## agent_quality.write_without_dual_config_sync

- 次数:1(首次记录,2026-05-09)
- 症状:修改 `.github/agents/*.agent.md`(Copilot 配置)后未同步更新 `.kimi/prompts/*.md`(Kimi 配置),导致两套 Agent 定义脱钩。
- 根因:未读 `.github/AGENT_CONTEXT.md` 中"保持 .github/skills/ 与 .kimi/skills/ 同步更新"原则;未读 `.kimi/AGENTS.md` 中 Copilot/Kimi 双轨说明。
- 固定流程:
  1. 修改任意 Agent 提示词前,先用 `Glob` 同时找出 Copilot 版(`.github/agents/<name>.agent.md`)和 Kimi 版(`.kimi/prompts/<name>.md`)
  2. 主稿写入后,**同时**更新两份配置(内容一致,只是 frontmatter 格式不同)
  3. Kimi 版无 YAML frontmatter,只有正文;Copilot 版需保留 `--- description/name/tools/user-invocable ---`
  4. 提交前用 `diff` 验证两版正文同步
- 影响:Kimi CLI 与 Copilot Chat 行为不一致,用户在两个入口看到的 Agent 能力差异。

## agent_quality.batch_too_large_single_write

- 次数:1(首次记录,2026-05-09)
- 症状:单次 `Write` 写入 470 行长文,质量被摊薄;每节细节都未达标。
- 根因:未启用项目里的"分批 + 过程文件"机制(`process/tmp/` + `process/current.md`)。
- 固定流程:
  1. 文档目标长度 > 200 行时,**强制分批**:按章节拆分,每节单独 Write/Edit
  2. 每节落盘后在 `.github/process/tmp/` 写一行进度("§4.1 完成 / §4.2 进行中")
  3. 全文完成后将进度卡片升级到 `summary/` 或删除
  4. 不允许一次性 Write 超过 300 行的长文
- 影响:质量被摊薄,用户难以审阅,返工率高。

## agent_quality.context_explosion_strategy_unused

- 次数:1(首次记录,2026-05-09)
- 症状:在长任务中未启用项目内置的"过程文件四层(current/summary/log/tmp)"机制,完全依赖 LLM 内置的 context compression。
- 根因:未读 `.kimi/AGENTS.md` 中的"上下文防爆炸策略";未读 `.github/process/RULES.md`。
- 固定流程:
  1. 任何超过单次响应可完成的任务,**必须**先在 `.github/process/tmp/` 起一个工作卡片
  2. 形成稳定结论时升级到 `summary/`
  3. 关键过程节点登记到 `log/`
  4. 完成后更新 `current.md` 的索引
  5. 不允许"任务全程只在主对话流中推进"
- 影响:长任务后期质量崩塌、关键决策无法回溯。
