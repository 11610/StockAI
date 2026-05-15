---
name: feedback
description: Run backtest feedback agent to evaluate past picks
---

Run the backtest feedback agent to evaluate previous stock picks against actual market performance.

```bash
python run_backtest_feedback_agent.py
```

Optional flags:
- `--save-only`: Save adjustments without full evaluation
- `--evaluate-only --limit 30 --lookahead 1,3,5,10`: Evaluate last 30 snapshots with multiple lookaheads
