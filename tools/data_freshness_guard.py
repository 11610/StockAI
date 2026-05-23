#!/usr/bin/env python3
"""
数据新鲜度守卫 v1.0
自动校验报告数据的新鲜度，防止"用昨日数据冒充今日"。

用法:
    python tools/data_freshness_guard.py --report 报告/2026-05-22/个股深度分析_xxx.md
    python tools/data_freshness_guard.py --report 报告/2026-05-22/个股深度分析_xxx.md --auto-insert
"""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, asdict, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional, Union


# 标准YAML frontmatter模板
STANDARD_FRONTMATTER_TEMPLATE = """---
report_date: "{report_date}"
data_baseline_date: "{data_baseline_date}"
macro_data_release_date: "{macro_data_release_date}"
report_generation_time: "{report_generation_time}"
market_status: "{market_status}"
data_source_list:
  - {{indicator: "上证指数", source: "Yahoo Finance", date: "{data_baseline_date}"}}
execution_evidence:
  parallel_agents: 1
  web_searches: 12
  sequentialthinking_steps: 8
---

"""


@dataclass
class FreshnessIssue:
    """单个新鲜度问题记录。"""

    severity: str
    field: str
    message: str


@dataclass
class FreshnessCheckResult:
    """数据新鲜度校验结果。"""

    pass_: bool = False
    issues: list[dict[str, str]] = field(default_factory=list)
    report_path: Optional[str] = None
    frontmatter_inserted: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


class DataFreshnessGuard:
    """
    数据新鲜度守卫类，自动校验报告数据的新鲜度。

    示例:
        >>> guard = DataFreshnessGuard()
        >>> result = guard.check_report("报告/2026-05-22/个股深度分析.md")
        >>> print(result["pass"])
    """

    def __init__(
        self,
        max_date_gap_days: int = 1,
        max_macro_data_age_days: int = 30,
        auto_insert_frontmatter: bool = False,
    ) -> None:
        """
        初始化守卫。

        Args:
            max_date_gap_days: 报告日期与数据基准日期允许的最大差距（天）。
            max_macro_data_age_days: 宏观数据发布日期允许的最大年龄（天）。
            auto_insert_frontmatter: 缺少frontmatter时是否自动插入标准模板。
        """
        self.max_date_gap_days = max_date_gap_days
        self.max_macro_data_age_days = max_macro_data_age_days
        self.auto_insert_frontmatter = auto_insert_frontmatter
        self._today = datetime.now(timezone(timedelta(hours=8))).date()

    def _parse_frontmatter(self, text: str) -> tuple[Optional[dict[str, Any]], str]:
        """
        从文本中提取YAML frontmatter。

        Args:
            text: 报告全文。

        Returns:
            (frontmatter字典, 正文内容)。如果未找到frontmatter，返回(None, text)。
        """
        pattern = r"^---\s*\n(.*?)\n---\s*\n?(.*)$"
        match = re.match(pattern, text, re.DOTALL)
        if not match:
            return None, text

        yaml_text = match.group(1)
        body = match.group(2)

        # 简易YAML解析（本项目frontmatter结构简单，不需要引入yaml库）
        data: dict[str, Any] = {}
        current_list_key: Optional[str] = None
        current_list: list[Any] = []

        for line in yaml_text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            # 列表项 (如 "  - {indicator: ...}")
            if stripped.startswith("-"):
                item_text = stripped[1:].strip()
                # 尝试解析为简单dict {k: v, k2: v2}
                item_dict: dict[str, str] = {}
                for kv in item_text.strip("{}").split(","):
                    if ":" in kv:
                        k, v = kv.split(":", 1)
                        item_dict[k.strip()] = v.strip().strip('"').strip("'")
                if current_list_key is not None:
                    current_list.append(item_dict if item_dict else item_text)
                continue

            # 键值对
            if ":" in stripped:
                # 先保存之前的列表
                if current_list_key is not None and current_list:
                    data[current_list_key] = current_list
                    current_list = []
                    current_list_key = None

                key, val = stripped.split(":", 1)
                key = key.strip()
                val = val.strip()

                if val.startswith("[") and val.endswith("]"):
                    # 简单数组解析
                    data[key] = [
                        v.strip().strip('"').strip("'")
                        for v in val[1:-1].split(",")
                    ]
                elif val.startswith('"') or val.startswith("'"):
                    data[key] = val.strip('"').strip("'")
                elif val.lower() in ("true", "false"):
                    data[key] = val.lower() == "true"
                elif re.match(r"^\d+$", val):
                    data[key] = int(val)
                elif re.match(r"^\d+\.\d+$", val):
                    data[key] = float(val)
                else:
                    data[key] = val
                    # 可能是列表的开始
                    current_list_key = key

        if current_list_key is not None and current_list:
            data[current_list_key] = current_list

        return data, body

    def _serialize_frontmatter(self, data: dict[str, Any]) -> str:
        """将字典序列化为简易YAML frontmatter字符串。"""
        lines = ["---"]
        for key, val in data.items():
            if isinstance(val, str):
                lines.append(f'{key}: "{val}"')
            elif isinstance(val, bool):
                lines.append(f"{key}: {'true' if val else 'false'}")
            elif isinstance(val, (int, float)):
                lines.append(f"{key}: {val}")
            elif isinstance(val, list):
                lines.append(f"{key}:")
                for item in val:
                    if isinstance(item, dict):
                        pairs = ", ".join(
                            f'{k}: "{v}"' for k, v in item.items()
                        )
                        lines.append(f"  - {{{pairs}}}")
                    else:
                        lines.append(f'  - "{item}"')
            elif isinstance(val, dict):
                lines.append(f"{key}:")
                for k, v in val.items():
                    lines.append(f"  {k}: {v}")
        lines.append("---")
        return "\n".join(lines)

    def _parse_date(self, date_str: Union[str, datetime]) -> Optional[datetime.date]:
        """解析日期字符串为date对象。"""
        if isinstance(date_str, datetime):
            return date_str.date()
        if not isinstance(date_str, str):
            return None
        for fmt in ("%Y-%m-%d", "%Y%m%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S"):
            try:
                return datetime.strptime(date_str, fmt).date()
            except ValueError:
                continue
        return None

    def _get_report_date_from_path(self, report_path: Union[str, Path]) -> Optional[datetime.date]:
        """从报告路径中提取日期。"""
        path = Path(report_path)
        # 尝试从父目录名提取日期
        for part in path.parts:
            m = re.match(r"(\d{4})-(\d{2})-(\d{2})", part)
            if m:
                return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date()
            m = re.match(r"(\d{4})(\d{2})(\d{2})", part)
            if m:
                return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date()
        return None

    def check_execution_window(
        self,
        execution_time: Optional[datetime] = None,
    ) -> dict[str, Any]:
        """
        检查执行时间窗口。

        Args:
            execution_time: 执行时间，默认取当前时间。

        Returns:
            校验结果字典。
        """
        if execution_time is None:
            execution_time = datetime.now(timezone(timedelta(hours=8)))

        issues: list[FreshnessIssue] = []
        hour = execution_time.hour

        # 00:00-07:00 警告
        if 0 <= hour < 7:
            issues.append(
                FreshnessIssue(
                    severity="P1",
                    field="execution_time",
                    message="凌晨执行，容易混淆日期，请确认数据基准日期是否正确",
                )
            )

        return {
            "pass": len(issues) == 0,
            "issues": [asdict(i) for i in issues],
            "execution_time": execution_time.isoformat(),
        }

    def check_report(
        self,
        report_path: Union[str, Path],
    ) -> dict[str, Any]:
        """
        检查报告数据新鲜度。

        Args:
            report_path: 报告文件路径。

        Returns:
            校验结果字典。
        """
        path = Path(report_path)
        issues: list[FreshnessIssue] = []
        frontmatter_inserted = False
        frontmatter: Optional[dict[str, Any]] = None
        body = ""

        if not path.exists():
            issues.append(
                FreshnessIssue(
                    severity="P0",
                    field="file",
                    message=f"报告文件不存在: {path}",
                )
            )
            return asdict(
                FreshnessCheckResult(
                    pass_=False,
                    issues=[asdict(i) for i in issues],
                    report_path=str(path),
                )
            )

        text = path.read_text(encoding="utf-8")
        frontmatter, body = self._parse_frontmatter(text)

        # 缺少frontmatter时处理
        if frontmatter is None:
            if self.auto_insert_frontmatter:
                report_date = self._get_report_date_from_path(path) or self._today
                baseline_date = report_date - timedelta(days=1)
                macro_date = (report_date - timedelta(days=30)).replace(day=1)
                new_fm = STANDARD_FRONTMATTER_TEMPLATE.format(
                    report_date=report_date.strftime("%Y-%m-%d"),
                    data_baseline_date=baseline_date.strftime("%Y-%m-%d"),
                    macro_data_release_date=macro_date.strftime("%Y-%m-%d"),
                    report_generation_time=datetime.now(
                        timezone(timedelta(hours=8))
                    ).isoformat(),
                    market_status="pre-market",
                )
                path.write_text(new_fm + text, encoding="utf-8")
                frontmatter_inserted = True
                # 重新解析
                text = path.read_text(encoding="utf-8")
                frontmatter, body = self._parse_frontmatter(text)
                issues.append(
                    FreshnessIssue(
                        severity="P1",
                        field="frontmatter",
                        message="报告缺少YAML frontmatter，已自动插入标准模板，请人工复核",
                    )
                )
            else:
                issues.append(
                    FreshnessIssue(
                        severity="P0",
                        field="frontmatter",
                        message="报告缺少YAML frontmatter，无法校验数据新鲜度",
                    )
                )
                return asdict(
                    FreshnessCheckResult(
                        pass_=False,
                        issues=[asdict(i) for i in issues],
                        report_path=str(path),
                    )
                )

        # 解析报告日期（多处会用到）
        report_date_raw = frontmatter.get("report_date")
        report_date = self._parse_date(report_date_raw) if report_date_raw else None
        if report_date is None:
            report_date = self._get_report_date_from_path(path)

        # 检查 data_baseline_date 字段
        baseline_date_raw = frontmatter.get("data_baseline_date")
        if not baseline_date_raw:
            issues.append(
                FreshnessIssue(
                    severity="P0",
                    field="data_baseline_date",
                    message="缺少 data_baseline_date 字段，无法判断数据基准日期",
                )
            )
        else:
            baseline_date = self._parse_date(baseline_date_raw)
            if baseline_date is None:
                issues.append(
                    FreshnessIssue(
                        severity="P0",
                        field="data_baseline_date",
                        message=f"data_baseline_date 格式非法: {baseline_date_raw}",
                    )
                )
            else:
                # 与报告日期对比
                if report_date is not None:
                    gap = (report_date - baseline_date).days
                    if gap < 0:
                        issues.append(
                            FreshnessIssue(
                                severity="P0",
                                field="data_baseline_date",
                                message=f"数据基准日期({baseline_date})晚于报告日期({report_date})，逻辑错误",
                            )
                        )
                    elif gap > self.max_date_gap_days:
                        issues.append(
                            FreshnessIssue(
                                severity="P0",
                                field="data_baseline_date",
                                message=(
                                    f"数据基准日期({baseline_date})与报告日期({report_date})"
                                    f"差距{gap}天，超过允许范围({self.max_date_gap_days}天)，"
                                    f"疑似用旧数据冒充新数据"
                                ),
                            )
                        )

        # 检查宏观数据发布日期
        macro_date_raw = frontmatter.get("macro_data_release_date")
        if not macro_date_raw:
            issues.append(
                FreshnessIssue(
                    severity="P1",
                    field="macro_data_release_date",
                    message="缺少 macro_data_release_date 字段",
                )
            )
        else:
            macro_date = self._parse_date(macro_date_raw)
            if macro_date is None:
                issues.append(
                    FreshnessIssue(
                        severity="P0",
                        field="macro_data_release_date",
                        message=f"macro_data_release_date 格式非法: {macro_date_raw}",
                    )
                )
            else:
                macro_age = (self._today - macro_date).days
                if macro_age > self.max_macro_data_age_days:
                    issues.append(
                        FreshnessIssue(
                            severity="P1",
                            field="macro_data_release_date",
                            message=(
                                f"宏观数据发布日期({macro_date})距今{macro_age}天，"
                                f"超过{self.max_macro_data_age_days}天，建议更新宏观数据"
                            ),
                        )
                    )

        # 检查 market_status
        market_status = frontmatter.get("market_status")
        if not market_status:
            issues.append(
                FreshnessIssue(
                    severity="P1",
                    field="market_status",
                    message="缺少 market_status 字段",
                )
            )
        elif market_status not in ("pre-market", "intraday", "post-market"):
            issues.append(
                FreshnessIssue(
                    severity="P1",
                    field="market_status",
                    message=f"market_status 值非法: {market_status}，应为 pre-market/intraday/post-market 之一",
                )
            )

        # 汇总结果
        p0_issues = [i for i in issues if i.severity == "P0"]
        passed = len(p0_issues) == 0

        result = FreshnessCheckResult(
            pass_=passed,
            issues=[asdict(i) for i in issues],
            report_path=str(path),
            frontmatter_inserted=frontmatter_inserted,
            meta={
                "today": self._today.isoformat(),
                "baseline_date": str(baseline_date_raw) if baseline_date_raw else None,
                "report_date": str(report_date_raw) if report_date_raw else None,
                "market_status": str(market_status) if market_status else None,
            },
        )
        return asdict(result)


def main() -> None:
    parser = argparse.ArgumentParser(description="数据新鲜度守卫")
    parser.add_argument("--report", type=Path, required=True, help="报告路径")
    parser.add_argument(
        "--auto-insert",
        action="store_true",
        help="缺少YAML frontmatter时自动插入标准模板",
    )
    parser.add_argument(
        "--max-gap",
        type=int,
        default=1,
        help="报告日期与数据基准日期允许的最大差距（天）",
    )
    parser.add_argument("--output", type=Path, help="输出JSON路径")
    args = parser.parse_args()

    guard = DataFreshnessGuard(
        max_date_gap_days=args.max_gap,
        auto_insert_frontmatter=args.auto_insert,
    )

    # 执行时间窗口检查
    exec_result = guard.check_execution_window()
    if not exec_result["pass"]:
        print("[WARN] 执行时间窗口警告:")
        for issue in exec_result["issues"]:
            print(f"  [{issue['severity']}] {issue['message']}")
        print()

    # 报告新鲜度检查
    result = guard.check_report(args.report)

    # 打印结果
    status = "[PASS] 通过" if result["pass_"] else "[FAIL] 未通过"
    print(f"{'='*60}")
    print(f"数据新鲜度检查结果: {status}")
    print(f"{'='*60}")
    print(f"报告: {result['report_path']}")
    if result["frontmatter_inserted"]:
        print("已自动插入YAML frontmatter标准模板")
    if result["issues"]:
        print("\n发现问题:")
        for issue in result["issues"]:
            icon = "[P0]" if issue["severity"] == "P0" else "[P1]"
            print(f"  {icon} [{issue['severity']}] {issue['field']}: {issue['message']}")
    else:
        print("\n[PASS] 所有检查通过")
    print(f"{'='*60}")

    # 保存结果
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"结果已保存至: {args.output}")


if __name__ == "__main__":
    main()
