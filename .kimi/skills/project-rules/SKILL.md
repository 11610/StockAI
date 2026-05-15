---
name: project-rules
description: "StockAI 项目开发规范。包含仓库事实、禁止引用项、代码风格、Agent 调度规则和过程文件机制。Use when: 修改本项目任何代码、创建新文件、运行分析脚本、调度 Agent 工作流。"
---

# StockAI 项目开发规范

## 一、仓库事实（不可假设未存在的目录/接口）

- Python 3.9.9，虚拟环境 `.venv/`，Windows PowerShell
- **无** `requirements.txt`，核心依赖：akshare、pandas、numpy、requests
- 代码中广泛导入 akshare、pandas、numpy，运行前确认已安装

## 二、已删除/不存在的旧目录（严禁引用）

- `trading/`（已移除）
- `data/`（已移除）
- `agents/backtest_feedback_agent.py`（已删除）
- `run_backtest.py`（已删除）
- `STRATEGY_MAINLINES.md`（已删除）

代码中对上述旧模块的引用均已包裹在 `try/except` fallback 中，**不应主动恢复或扩散调用**。

## 三、入口优先级

| 入口 | 定位 |
|------|------|
| `.github/agents/stock-daily-router.agent.md` | **VS Code 聊天主入口** |
| `agent_runtime/*/service.py` | Agent 运行实现层 |
| `main.py` | 仅本地菜单封装，**不是聊天主入口** |
| `backtest/backtest_policy_expectation.py` | 研究/校验脚本，**不是每日 live 链路** |

## 四、开发惯例

### 编码规范
- 文件头统一 `from __future__ import annotations`
- 广泛使用类型注解（`typing` 模块）
- 源码注释与文档以中文为主

### 数据安全转换
- 涉及外部 DataFrame 或 API 返回值的模块，内联定义 `_safe_float` 辅助函数
- DataFrame 列名匹配使用 `_match_column(df, keywords)`，兼容 akshare 中文列名差异

### 日期处理
- **统一入口**：`analysis/trading_calendar.py` 是全项目唯一的交易日判断权威来源
- **禁止**直接把 `pandas.Timestamp` 与 `akshare` 返回的 `datetime.date` 混比

### 过程文件机制
- `data/summary/current.md`：只保留当前有效状态，必须包含 summary/log 索引
- `data/summary/`：短事实、短结论、短索引卡片；同一主题只保留一张当前有效卡片
- `data/logs/`：记录时间、动作、结果、影响
- `data/tmp/`：只放进行中任务，完成后必须升级、记录或删除

## 五、策略规则

- 全项目统一按**每日行情分析总指挥**执行：宏观 -> 板块 -> 个股 -> 审核 -> 回测修正
- 不再使用双主线，不再使用锂矿主题深研主线
- `stock_picker` 的 A/B 轨只是内部候选分桶，**不是项目双主线**
- 同一错误键在错误日志中累计达到 3 次后，固定处理流程以 `data/summary/repeated-error-playbook.md` 为准

## 六、数据源与合规边界

- 政治局会议、国常会等高层政策语义事件，默认优先引用 `analysis/policy_expectation.py` 的官方源自动抓取结果（gov.cn）
- 第三方财经媒体或博主解读只能作为线索，**不作为主事实源**
- 不批量转载或长段摘录第三方文章正文
- `policy_events_manual.csv` 仅在 `include_manual=True` 时作为可选手工补充模板

## 七、修改文件后的义务

如果修改了任何 AGENTS.md 中提到的文件/样式/结构/配置/工作流，**必须同步更新对应的 AGENTS.md 文件**以保持信息一致。

## 八、已知缺陷与架构债务（必读）

项目当前已知的 bug、功能缺失和架构债务已汇总在：

> **`.kimi/skills/project-context/SKILL.md`**（与 `.github/skills/project-context/SKILL.md` 双轨同步）

关键速览（执行代码修改前请查阅全文）：
- 🔴 **2 个直接影响正确性的 bug**：`sector_scout` 权重定义与计算不一致；`stock_reviewer` fund_flow 比较逻辑含 bool 参与数值比较
- 🟠 **排查困难**：orchestrator 子进程 stdout 重定向到 DEVNULL，43 次 price_history 失败无日志
- 🟡 **功能未闭环**：回测反馈"按需挂载"非每日自动；reviewer 全部淘汰时不回滚 picker；data_gaps 始终为空
- 🟢 **文档债务**：math-doc §8-§13 未完成；V1.0 编排方案待审核

**任何修改代码的 Agent 必须先阅读该文档，避免重复踩已知坑。**
