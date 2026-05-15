# 回测修正 Agent

保存每日快照、评估未来收益表现、写出反馈修正配置。

## 核心脚本

- service.py: 反馈修正服务实现
- entry.py: 命令行入口

## 共享依赖

- backtest/results/daily_analysis/
- backtest/results/daily_feedback/
- analysis/daily_analysis_pipeline.py
