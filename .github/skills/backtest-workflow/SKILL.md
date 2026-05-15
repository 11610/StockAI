---
name: backtest-workflow
description: "回测修正标准化流程。包含每日快照评估、推荐跟踪状态机、失败归因、修正参数生成和保守调整规则。Use when: 运行回测修正、评估历史分析质量、调整策略参数、分析推荐股票跟踪表现。"
---

# 回测修正标准化流程

## 一、核心产物路径

| 产物 | 路径 | 说明 |
|------|------|------|
| 每日快照 | `backtest/results/daily_analysis/YYYY-MM-DD.json` | 总指挥日报的结构化输出 |
| 反馈摘要 | `backtest/results/daily_feedback/feedback_summary.json` | 回测统计汇总 |
| 修正配置 | `backtest/results/daily_feedback/feedback_adjustments.json` | 策略参数修正建议 |
| 推荐跟踪 | `backtest/results/daily_feedback/recommendation_tracking.json` | 逐票每日状态机跟踪 |
| 失败记录 | `backtest/results/daily_feedback/prediction_failures.jsonl` | 预测失败归因（逐行 JSON） |

## 二、运行入口

```bash
# CLI 方式（本地补跑）
python run_backtest_feedback_agent.py --evaluate-only --limit 30 --lookahead 1,3,5,10

# 编程方式
from agent_runtime.backtest_feedback.service import run_feedback_loop
result = run_feedback_loop(
    save_today=True,           # 是否先保存今日快照
    evaluate_history=True,     # 是否评估历史
    limit=30,                  # 评估最近 N 条快照
    lookahead_windows=(1, 5, 10),  # 观察窗口（交易日）
)
```

## 三、推荐跟踪状态机（核心逻辑）

对每只被推荐股票，从推荐日起每日跟踪，直到触发以下任一状态：

```
active（持续观察）
  ├── hit_target（达到目标价）→ 成功，评分 1.0
  ├── hit_stop_loss（触发止损）→ 失败，评分 0.0
  └── timed_out_failure（跟踪 20 个交易日仍未达预期）→ 失败，评分 0.0
```

**跟踪上限**：`TRACKING_TIMEOUT_TRADE_DAYS = 20`（约一个自然月）。

**每日判定顺序**（必须按此顺序）：
1. 先检查是否达到目标价 `actual_close >= evaluation_target_price`
2. 再检查是否触发止损 `actual_close <= stop_loss_price`
3. 最后检查是否达到跟踪上限 `trade_day_count >= 20`

## 四、评估指标定义

| 指标 | 计算方式 | 阈值 |
|------|---------|------|
| 市场方向命中率 | 宏观预测方向 vs 实际方向 | < 0.45 触发修正 |
| 重点标的命中率 | Top buys 平均收益 > 0 的比例 | < 0.45 触发修正 |
| 终态逐票命中率 | 达到目标价 / 总推荐数 | < 0.45 触发修正 |
| 平均基准收益 | 上证指数在对应窗口的实际收益 | 参考项 |

## 五、保守修正规则（样本 >= 5 时才生效）

```python
# 默认修正参数
DEFAULT_FEEDBACK_ADJUSTMENTS = {
    "bias_position_scale": {
        "bullish": 1.0,
        "neutral": 1.0,
        "bearish": 0.8,
    },
    "emotion_position_cap": {
        "hot": 0.55,
        "overheat": 0.35,
        "ebb": 0.25,
    },
}
```

**触发条件与修正动作**：

1. **5日方向命中率 < 0.45**
   - 动作：`bias_position_scale["bullish"] = 0.9`
   - 说明：宏观偏多时降低仓位放大系数

2. **5日重点标的命中率 < 0.45**
   - 动作：`emotion_position_cap["hot"] = 0.45`，`emotion_position_cap["overheat"] = 0.30`
   - 说明：收紧情绪过热阶段的仓位上限

3. **终态逐票命中率 < 0.45**（且样本 >= 5）
   - 动作：`bias_position_scale["neutral"] = 0.9`
   - 说明：中性环境下也降低仓位

4. **bearish 判断 5日准确率 >= 0.6 且平均收益 < 0**
   - 动作：`bias_position_scale["bearish"] = 0.75`
   - 说明：偏空判断有效，进一步压低偏空仓位

5. **样本 < 5**
   - 动作：只允许保守修正，不调整核心判断逻辑
   - 输出：`"可回测样本少于 5 条，暂时只保守修正仓位，不调整核心判断逻辑。"`

## 六、失败归因分类

| 终态 | 归因逻辑 | 记录位置 |
|------|---------|---------|
| hit_stop_loss | "止损位先被击穿，说明趋势判断或入场位置失效。" | prediction_failures.jsonl |
| timed_out + 市场偏空 + 收益 <= 0 | "市场偏空阶段下个股未能对抗系统性压力。" | prediction_failures.jsonl |
| timed_out + 情绪过热/退潮 + 收益 <= 0 | "情绪阶段不利于持仓扩散。" | prediction_failures.jsonl |
| timed_out + 有正收益但未达目标 | "在 N 个交易日内虽有正收益，但仍未达到目标价。" | prediction_failures.jsonl |
| timed_out + 收益未达预期阈值 | "在 N 个交易日内收益未达到预期阈值 X%。" | prediction_failures.jsonl |

## 七、操作流程 checklist

- [ ] 确认 `backtest/results/daily_analysis/` 下有足够历史快照（>= 5 条）
- [ ] 检查交易日历是否可用（`analysis/trading_calendar.py`）
- [ ] 运行回测修正，生成 feedback_summary.json
- [ ] 检查修正建议是否触发仓位调整
- [ ] 将 adjustments 同步到总指挥的仓位系数计算中
- [ ] 查看 prediction_failures.jsonl，识别重复失败模式
- [ ] 同一错误键累计 3 次后，按 `data/summary/repeated-error-playbook.md` 处理

## 八、注意事项

- **不要把单日结果当长期结论**：回测修正需要时间积累样本
- **修正优先作用于仓位缩放和情绪阶段上限**：不要直接篡改底层策略代码
- **找不到价格数据时标记 unavailable**：不做缓存、不回退、不兜底
- **终态评分只有 0 或 1**：没有中间态，避免模糊评价
