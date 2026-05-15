# Agent 统一入口

## 用途

本文件承接原先的架构说明、阅读手册与策略主线说明，作为除 AGENTS.md 之外的唯一统一入口面。

新会话默认按下面顺序读取：

1. AGENTS.md：确认仓库事实、入口优先级、数据源边界与禁止引用项
2. 当前触发的 .github/agents/*.agent.md：确认当前角色的任务与输出契约
3. .github/AGENT_CONTEXT.md：确认阅读顺序、真实入口、单主线流程与对应运行目录
4. `data/summary/current.md`（优先）或 `.github/process/current.md`（兼容）：确认当前仓库状态、最近决策与应优先回看的索引
5. `.github/skills/workflow-discipline/SKILL.md`（Copilot侧）或 `.kimi/skills/workflow-discipline/SKILL.md`（Kimi侧）：工作流纪律（先调研→再规划→后执行）
6. 对应 agent_runtime 目录下的 README.md 与主脚本
6. 仅当 current 或 summary 指向某段历史时，再回读 `data/logs/` 或 `.github/process/log/`

## 真实入口与可选入口

### 真实入口（双轨并行）

| 平台 | 主入口 | 说明 |
|------|--------|------|
| **Kimi Code CLI** | `.kimi/agents/stock-daily-router.yaml` | 推荐主入口，串行Agent调度（模式B） |
| **VS Code Chat (Copilot)** | `.github/agents/stock-daily-router.agent.md` | 遗留入口，仍可使用 |

- Kimi 子 Agent 入口：`.kimi/agents/*.yaml`
- Copilot 子 Agent 入口：`.github/agents/*.agent.md`

### 可选本地 CLI 入口

- run_daily_commander.py：daily_commander 的薄封装
- run_backtest_feedback_agent.py：backtest_feedback 的薄封装
- main.py：本地菜单封装，只用于手动补跑，不是 VS Code 聊天入口

### 研究 / 校验入口

- backtest/backtest_policy_expectation.py：政策事件研究与回测校验脚本，不是每日 live 主链路

## 单主线工作流

本项目只保留一条主线：每日行情分析总指挥。

固定顺序：

1. 宏观分析师
2. 板块行情侦察员
3. 个股寻找专家
4. 审核专家
5. 快照落盘与回测修正闭环

关键规则：

- 总指挥只做路由、汇总和落盘，不替代下游分析
- 个股阶段的 A/B 轨只是 stock_picker 内部候选分桶，不是项目双主线
- 高层政策语义事件优先使用 analysis/policy_expectation.py 的官方自动抓取结果
- 第三方财经媒体或博主解读只作线索，不直接当主事实源

## 目录与阅读面

### .github

- .github/agents/：Agent 提示词与路由定义
- .github/APIToken.md：Tushare Token 配置
- .github/process/：轻量过程文件，承接当前状态、摘要卡片、日志与临时工作区

### 运行层

- agent_runtime/daily_commander/：总指挥运行目录
- agent_runtime/macro_analyst/：宏观分析实现
- agent_runtime/sector_scout/：板块筛选实现
- agent_runtime/stock_picker/：候选股筛选实现
- agent_runtime/stock_reviewer/：风险审核实现
- agent_runtime/backtest_feedback/：回测修正实现

### 共享实现层

- analysis/：交易日、财报、宏观过滤、政策事件等共享分析模块
- backtest/：研究脚本与结果产物
- 金融分析知识库/：定性框架摘要，只作补充，不替代实时脚本

## 七个 Agent 的最小阅读路径

### 每日行情分析总指挥

1. .github/agents/stock-daily-router.agent.md
2. agent_runtime/daily_commander/README.md
3. agent_runtime/daily_commander/pipeline.py
4. agent_runtime/daily_commander/entry.py

### 宏观分析师

1. .github/agents/stock-macro-analyst.agent.md
2. agent_runtime/macro_analyst/README.md
3. agent_runtime/macro_analyst/service.py

### 板块行情侦察员

1. .github/agents/stock-sector-scout.agent.md
2. agent_runtime/sector_scout/README.md
3. agent_runtime/sector_scout/service.py

### 个股寻找专家

1. .github/agents/stock-picker.agent.md
2. agent_runtime/stock_picker/README.md
3. agent_runtime/stock_picker/service.py

### 审核专家

1. .github/agents/stock-reviewer.agent.md
2. agent_runtime/stock_reviewer/README.md
3. agent_runtime/stock_reviewer/service.py

### 回测修正Agent

1. .github/agents/backtest-feedback.agent.md
2. agent_runtime/backtest_feedback/README.md
3. agent_runtime/backtest_feedback/service.py
4. agent_runtime/backtest_feedback/entry.py

### 数学建模专家

1. .github/agents/stock-math-model-expert.agent.md
2. backtest/macro_leadlag_review_pending/ 下当前审核稿与设计稿产物
3. 仅在用户要求“模型参数确认 / 权重确认 / 数学审核 / 机器学习与深度学习扩展审稿”时由总指挥调度

说明：

- 数学建模专家不属于每日 live 主链路的固定步骤，而是“宏观回测设计审核”扩展流程中的审稿 Agent。
- 它不负责给出市场结论，而负责审核模型、参数、权重、统计检验与机器学习扩展是否合理。

## 轻量过程文件机制

默认首读：

1. .github/process/current.md
2. .github/process/summary/ 下与当前主题直接相关的卡片

按需回读：

1. .github/process/log/ 下被 current 或 summary 明确指向的日志
2. .github/process/tmp/ 下仍在进行中的临时文件

规则：

- tmp 只放当前假设、当前阻塞、下一步动作
- summary 只放短事实、短结论、短索引
- log 只记时间、动作、结果、影响，不堆原始长输出
- 清理规则见 .github/process/RULES.md

## 共享层下钻顺序

如果 Agent 需要更深层实现，请按下面顺序继续下钻：

1. analysis/
2. backtest/results/
3. 金融分析知识库/

不要再扩散到已删除的 trading/ 旧目录或不存在的运行模块。