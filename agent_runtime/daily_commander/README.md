# 每日行情分析总指挥

把每日快照构建、渲染、保存整理成 Agent 可直接调用的脚本。

## 核心脚本

- pipeline.py: 快照构建、渲染、保存的包装层
- entry.py: 命令行入口

## 默认产物

保存 JSON 快照后自动导出同名 HTML/PDF 日报：
`backtest/results/daily_analysis/{date}.json` / `{date}-report.html` / `{date}-report.pdf`

## 共享依赖

- analysis/daily_analysis_pipeline.py
- analysis/ultimate_strategy.py
- analysis/trading_calendar.py
- .github/APIToken.md
