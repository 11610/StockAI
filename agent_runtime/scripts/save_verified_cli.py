"""核实数据统一保存脚本。

将prompt中重复的多行 `python -c` 调用 save_verified_data 提取为CLI工具。

用法：
    python -m agent_runtime.scripts.save_verified_cli <配置文件路径>

配置文件格式（JSON）：
    {
        "analysis_date": "2026-05-15",
        "task_name": "macro_analyst",
        "items": [
            {
                "indicator_type": "index_spot",
                "indicator_key": "sh000001",
                "data": {"close": 3300, "change_pct": 1.2},
                "source": "browser_verified",
                "is_realtime": false
            }
        ]
    }
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def save_from_config(config_path: str) -> list[str]:
    """从配置文件读取核实数据并保存到指标仓库。"""
    results: list[str] = []
    path = Path(config_path)

    if not path.exists():
        return [f"配置文件不存在: {config_path}"]

    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"配置文件解析失败: {exc}"]

    analysis_date = config.get("analysis_date", "")
    task_name = config.get("task_name", "")
    items = config.get("items", [])

    if not analysis_date or not task_name:
        return ["配置缺少 analysis_date 或 task_name"]

    try:
        from agent_runtime.analysis_logging import ProcessContext
        from agent_runtime.verification import save_verified_data

        context = ProcessContext(analysis_date=analysis_date, task_name=task_name)
        saved = save_verified_data(items, context)
        results.extend(saved)
    except Exception as exc:
        results.append(f"保存失败: {exc}")

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="保存核实后的数据到指标仓库")
    parser.add_argument("config_path", help="配置文件路径（JSON格式）")
    args = parser.parse_args()

    results = save_from_config(args.config_path)

    errors = [r for r in results if r.startswith("ERROR") or "失败" in r or "不存在" in r or "缺少" in r]
    if errors:
        print("保存失败:")
        for e in errors:
            print(f"  - {e}")
        return 1
    else:
        print(f"保存成功: {len(results)} 项")
        for r in results:
            print(f"  - {r}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
