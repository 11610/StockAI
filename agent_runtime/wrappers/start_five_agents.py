"""Start 5 visible terminal windows, each running a Kimi Agent."""

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KIMI = "kimi"
CONFIG = ROOT / ".kimi" / "config.toml"

AGENTS = [
    {
        "name": "macro",
        "yaml": ROOT / ".kimi" / "agents" / "stock-macro-analyst.yaml",
        "prompt": "Analysis date: 2026-05-11. You are the A-share macro analyst. Please perform a complete macro analysis covering: CPI/PPI/PMI/M2/margin/zt-dt. Output: rating, position coefficient, emotion stage, bull/bear probability, key drivers, key risks. Save your detailed conclusion to data/products/macro_2026-05-11.json",
    },
    {
        "name": "sector",
        "yaml": ROOT / ".kimi" / "agents" / "stock-sector-scout.yaml",
        "prompt": "Analysis date: 2026-05-11. You are the sector scout. Scan all A-share industry boards, score them on 5 dimensions (pct/vol/flow/launch/narrative), exclude any with >5 days launch or >15% 10d gain. Output top 3-5 sectors with scores and reasons. Save to data/products/sector_2026-05-11.json",
    },
    {
        "name": "stock",
        "yaml": ROOT / ".kimi" / "agents" / "stock-picker.yaml",
        "prompt": "Analysis date: 2026-05-11. You are the stock picker. First read data/products/sector_2026-05-11.json to get strong sectors. Then scan constituents of those sectors, split into A-track (1-3% today) and B-track (<1% today with volume expansion). Exclude any >5% today. For each candidate: technical analysis, cycle gate, fundamental deep-read, 1y/3y/5y profit forecast. Save to data/products/stock_2026-05-11.json",
    },
    {
        "name": "review",
        "yaml": ROOT / ".kimi" / "agents" / "stock-reviewer.yaml",
        "prompt": "Analysis date: 2026-05-11. You are the risk reviewer. First read data/products/stock_2026-05-11.json to get candidates. Then for each: Stage1 hard checks (ST/limit-down/negative-news/fund-outflow), Stage2 V4.0 logic audit (fact-anchor/causal-chain/scenario/stop-loss/red-team/3-objections). Output pass/degrade/eliminate for each. Save to data/products/review_2026-05-11.json",
    },
    {
        "name": "feedback",
        "yaml": ROOT / ".kimi" / "agents" / "backtest-feedback.yaml",
        "prompt": "Analysis date: 2026-05-11. You are the backtest feedback agent. Review historical snapshots in backtest/results/daily_analysis/, evaluate recommendation performance, output bias adjustments and parameter corrections. Save to data/products/feedback_2026-05-11.json",
    },
]


def start_agent(agent: dict) -> subprocess.Popen:
    """Launch a visible cmd window running one Kimi Agent."""
    prompt_escaped = agent["prompt"].replace('"', '\\"')
    cmd_line = (
        f'{KIMI} --print --yolo '
        f'--config-file "{CONFIG}" '
        f'--agent-file "{agent["yaml"]}" '
        f'--prompt "{prompt_escaped}"'
    )
    # Use cmd /k so the window stays open after kimi finishes
    full_cmd = f'{cmd_line} && echo === {agent["name"].upper()} AGENT DONE === && pause'

    proc = subprocess.Popen(
        ["cmd", "/k", full_cmd],
        creationflags=subprocess.CREATE_NEW_CONSOLE,
        cwd=str(ROOT),
    )
    return proc


def main() -> int:
    print("=" * 60)
    print("Launching 5 visible Kimi Agent terminals")
    print("=" * 60)

    processes = []
    for agent in AGENTS:
        proc = start_agent(agent)
        processes.append({"name": agent["name"], "proc": proc})
        print(f"  [{agent['name']}] PID {proc.pid} started")
        time.sleep(1)  # stagger starts slightly

    print("\nAll 5 agents launched. Waiting for completion...")
    print("Products will be saved to data/products/")
    print("=" * 60)

    # Save PID registry for commander to poll
    registry = {
        "start_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "agents": [
            {"name": p["name"], "pid": p["proc"].pid}
            for p in processes
        ],
    }
    registry_path = ROOT / "data" / "logs" / "agents" / "registry.json"
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    import json
    registry_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")

    # Wait loop
    try:
        while True:
            running = []
            for p in processes:
                if p["proc"].poll() is None:
                    running.append(p["name"])
            if not running:
                print("\nAll agents completed!")
                break
            print(f"  Still running: {', '.join(running)}")
            time.sleep(30)
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
