"""Agent产物统一验证脚本。

将prompt中重复的多行 `python -c` 代码块提取为可维护的CLI工具。

用法：
    python -m agent_runtime.scripts.verify_cli <产物路径> <agent类型>

示例：
    python -m agent_runtime.scripts.verify_cli data/products/macro_2026-05-15.json macro
    python -m agent_runtime.scripts.verify_cli data/products/stock_2026-05-15.json stock
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def verify(product_path: str, agent_type: str) -> list[str]:
    """验证Agent产物，返回错误列表（空列表表示通过）。"""
    errors: list[str] = []
    path = Path(product_path)

    # 1. 文件存在性检查
    if not path.exists():
        return [f"产物文件不存在: {product_path}"]

    # 2. JSON解析检查
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"产物JSON解析失败: {exc}"]
    except Exception as exc:
        return [f"产物读取失败: {exc}"]

    # 3. Schema校验
    try:
        from agent_runtime.schemas import validate_product
        schema_errors = validate_product(data, agent_type)
        errors.extend(schema_errors)
    except Exception as exc:
        errors.append(f"Schema校验异常: {exc}")

    # 4. 内容质量校验
    try:
        from agent_runtime.verification import verify_product
        content_errors = verify_product(product_path, agent_type)
        errors.extend(content_errors)
    except Exception as exc:
        errors.append(f"内容校验异常: {exc}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Agent产物自检验证")
    parser.add_argument("product_path", help="产物文件路径")
    parser.add_argument(
        "agent_type",
        choices=["macro", "sector", "stock", "review", "backtest"],
        help="Agent类型",
    )
    args = parser.parse_args()

    errs = verify(args.product_path, args.agent_type)

    if errs:
        print("校验失败:")
        for e in errs:
            print(f"  - {e}")
        return 1
    else:
        print("校验通过")
        return 0


if __name__ == "__main__":
    sys.exit(main())
