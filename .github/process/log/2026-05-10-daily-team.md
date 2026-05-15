# stock-daily-team 归档 — 2026-05-10

- 触发日期: 2026-05-10（周日）
- 分析参考日: 2026-05-08（周五收盘）
- 任务类型: 每日复盘 + 8只指定标的深度分析
- 归档时间: 2026-05-10T18:20:00+08:00
- 状态: 全部完成

---

## 一、执行摘要

| 步骤 | 产物 | 状态 |
|---|---|---|
| D01 交易日校验 + 工作区初始化 | `.github/process/tmp/stock-daily-team/` | 完成 |
| D02 宏观环境分析 | `macro-output.md` | 完成 |
| D03 板块评估 | `sector-output.md` | 完成 |
| D04 选股深度分析 | `picker-output.md` | 完成 |
| D05 风险审核 | `reviewer-output.md` | 完成 |
| D06 快照落盘 + HTML/PDF | `2026-05-08.json` / `-report.html` / `-report.pdf` | 完成 |
| D07 V4.0 日报组装 | `daily-report-v4.md` | 完成 |
| D08 回测反馈 | idle（用户未触发） | 跳过 |
| D09 归档 | 本文件 | 完成 |

---

## 二、核心结论

### 宏观
- 评级: **neutral（中性）**
- 仓位系数: **0.55**（建议总仓位不超过55%）
- 情绪阶段: balanced（均衡）
- 牛市概率45%，熊市概率55%

### 板块强弱（基于8只标的反向推断）
| 板块 | 状态 | 代表标的 |
|---|---|---|
| 人形机器人减速器 | strong | 绿的谐波、五洲新春、中大力德 |
| 海风/新能源 | mild | 永鼎股份、明阳智能 |
| 锂电产业链 | weak | 江特电机 |
| 智慧口岸/安防 | weak | 盛视科技 |
| 新能源/环保 | weak | 东方新能 |

### 个股轨道与仓位

| 标的 | 代码 | picker轨道 | reviewer结论 | 建议仓位 | 止损锚点 |
|---|---|---|---|---|---|
| 绿的谐波 | sh688017 | A轨 | 通过(系数1.0) | **8%** | 跌破MA20(213.90元) |
| 永鼎股份 | sh600105 | B轨 | 通过(系数1.0) | **5%** | 跌破MA20(42.33元) |
| 明阳智能 | sh601615 | B轨 | 通过(系数1.0) | **5%** | 跌破MA20(16.39元) |
| 中大力德 | sz002896 | B轨 | 通过(系数1.0) | **5%** | 跌破MA20(72.50元) |
| 五洲新春 | sh603667 | 观望 | 通过(系数1.0) | **5%** | 跌破MA20(69.24元) |
| 江特电机 | sz002176 | B轨 | 降级(系数0.5) | **2.5%** | 跌破MA20(12.81元) |
| 盛视科技 | sz002990 | 观望 | 降级(系数0.5) | **0%** | — |
| 东方新能 | sz002310 | 回避 | 淘汰(系数0.0) | **0%** | — |

**总仓位建议: 30.5%**（在宏观仓位系数0.55范围内）

### 关键风险
1. 东方新能股价3.22元，Q1亏损，毛利率-71.6%，存在ST/退市风险 —— 坚决回避
2. 绿的谐波单日+14.1%，短期获利回吐压力大
3. 北向资金/指数数据缺失（akshare东方财富接口限流），外资流向不可见
4. 人形机器人概念三只标的同日大涨，板块是否过热待验证

---

## 三、数据问题记录

- akshare 东方财富接口限流，导致：
  - 沪深300/上证/创业板官方指数日线缺失
  - 板块全表数据缺失
  - PE/PB数据缺失
  - 北向资金"当日成交净买额"字段全部为NaN
  - 公司新闻接口失效
- 实际使用数据源：akshare 新浪源（stock_zh_a_spot, stock_zh_a_daily）+ 腾讯源

---

## 四、产物清单

| 产物 | 路径 |
|---|---|
| V4.0 日报 | `.github/process/tmp/stock-daily-team/daily-report-v4.md` |
| 宏观分析 | `.github/process/tmp/stock-daily-team/macro-output.md` |
| 板块评估 | `.github/process/tmp/stock-daily-team/sector-output.md` |
| 选股分析 | `.github/process/tmp/stock-daily-team/picker-output.md` |
| 风险审核 | `.github/process/tmp/stock-daily-team/reviewer-output.md` |
| 快照JSON | `backtest/results/daily_analysis/2026-05-08.json` |
| 快照HTML | `backtest/results/daily_analysis/2026-05-08-report.html` |
| 快照PDF | `backtest/results/daily_analysis/2026-05-08-report.pdf` |
| 最新快照软链接 | `backtest/results/daily_analysis/latest.json` / `latest-report.html` / `latest-report.pdf` |
| 原始数据 | `.github/process/tmp/stock-daily-team/raw_data.json` |

---

## 五、团队成员

| 角色 | Agent名 | 任务 |
|---|---|---|
| Lead | stock-daily-router | 统筹、D01/D06/D07/D09 |
| 宏观分析师 | macro-analyst-3 | D02 宏观分析 |
| 板块侦察 | sector-scout | D03 板块评估 |
| 选股器 | stock-picker | D04 选股分析 |
| 审核员 | stock-reviewer | D05 风险审核 |

---

*归档完成。如需查看详细内容，请查阅上述产物路径。*
