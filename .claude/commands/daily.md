---
name: daily
description: Run the daily analysis commander pipeline
---

Run the full daily analysis pipeline.

```bash
python run_daily_commander.py
```

This executes: macro analysis -> sector scout -> stock picker -> reviewer -> snapshot persistence.
