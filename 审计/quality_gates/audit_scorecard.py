#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
审计Agent评分档案长期追踪系统
================================
StockAI 项目专用 - 可验证、可追责的强制机制

功能:
    1. 记录每次审计结果
    2. 自动累计评分与等级状态判定
    3. 触发预警（状态变化、连续FAIL）
    4. JSON 持久化存储
    5. 文本/CSV 报告生成
    6. CLI 命令行接口

技术约束:
    - Python 3.9+
    - Windows 兼容
    - 仅使用标准库 (json, datetime, pathlib, argparse, csv, sys)

用法:
    python audit_scorecard.py record --agent stock-picker --report Q3_xxx.md --gate-score 16/18 --gate-verdict PASS --audit-patch Q3_patch.md --audit-score 5/6 --audit-verdict PASS
    python audit_scorecard.py status --agent stock-picker
    python audit_scorecard.py report
    python audit_scorecard.py penalize --agent stock-picker --reason "虚假Fresh Context" --points -1
    python audit_scorecard.py export --format csv --output report.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Optional


# ──────────────────────────────────────────────────────────────
# 配置常量
# ──────────────────────────────────────────────────────────────
DEFAULT_DB_PATH: Path = Path(__file__).with_name("audit_scorecard_db.json")

# 评分规则映射
VERDICT_POINTS: dict[str, int] = {
    "PASS": 1,
    "WARNING": 0,
    "FAIL": -1,
}

# 等级状态阈值
STATUS_NORMAL: str = "正常"
STATUS_WARNING: str = "警告"
STATUS_RESTRICTED: str = "限制"

# 预警文案
ALERT_NEGATIVE: str = "【预警】累计评分 < 0：该Agent需加强自查"
ALERT_CONSECUTIVE_FAIL: str = "【严重】连续3次FAIL：该Agent产出需100%人工复核"
ALERT_RESTRICTED: str = "【限制】累计评分 <= -4：该Agent禁止声称Fresh Context"

# 违规原因对应的额外扣分（仅作提示参考，实际以 penalize 传入为准）
PENALTY_REASONS: dict[str, int] = {
    "虚假Fresh Context": -1,
    "编造数据来源": -2,
}


# ──────────────────────────────────────────────────────────────
# 核心数据模型
# ──────────────────────────────────────────────────────────────
class AuditRecord(dict):
    """单条审计记录，兼容 dict 访问。"""

    def __init__(
        self,
        date: str,
        agent_name: str,
        report_file: str,
        gate_script: str,
        gate_score: str,
        gate_verdict: str,
        audit_patch_file: str,
        audit_gate_score: str,
        audit_gate_verdict: str,
        violations: Optional[list[str]] = None,
        points_delta: int = 0,
        notes: str = "",
    ) -> None:
        super().__init__(
            date=date,
            agent_name=agent_name,
            report_file=report_file,
            gate_script=gate_script,
            gate_score=gate_score,
            gate_verdict=gate_verdict,
            audit_patch_file=audit_patch_file,
            audit_gate_score=audit_gate_score,
            audit_gate_verdict=audit_gate_verdict,
            violations=violations or [],
            points_delta=points_delta,
            notes=notes,
        )

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "AuditRecord":
        return cls(**d)


# ──────────────────────────────────────────────────────────────
# 持久化层
# ──────────────────────────────────────────────────────────────
class ScorecardDB:
    """JSON 文件持久化封装。"""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path: Path = db_path or DEFAULT_DB_PATH
        self._ensure_db()

    def _ensure_db(self) -> None:
        if not self.db_path.exists():
            self._write({"records": []})

    def _read(self) -> dict[str, Any]:
        with self.db_path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _write(self, data: dict[str, Any]) -> None:
        with self.db_path.open("w", encoding="utf-8", newline="") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def append(self, record: AuditRecord) -> None:
        data = self._read()
        data["records"].append(dict(record))
        self._write(data)

    def get_all_records(self) -> list[AuditRecord]:
        data = self._read()
        return [AuditRecord.from_dict(r) for r in data.get("records", [])]

    def get_agent_records(self, agent_name: str) -> list[AuditRecord]:
        return [r for r in self.get_all_records() if r["agent_name"] == agent_name]

    def reset(self) -> None:
        """清空数据库（谨慎使用）。"""
        self._write({"records": []})


# ──────────────────────────────────────────────────────────────
# 业务逻辑层
# ──────────────────────────────────────────────────────────────
class AuditScorecard:
    """审计评分档案核心引擎。"""

    def __init__(self, db: Optional[ScorecardDB] = None) -> None:
        self.db = db or ScorecardDB()

    # ── 规则计算 ─────────────────────────────────────────────
    @staticmethod
    def verdict_to_points(verdict: str) -> int:
        """根据审计门控裁决计算基础得分。"""
        return VERDICT_POINTS.get(verdict.upper(), 0)

    @staticmethod
    def cumulative_status(score: int) -> str:
        """根据累计评分判断等级状态。"""
        if score >= 0:
            return STATUS_NORMAL
        if -3 <= score <= -1:
            return STATUS_WARNING
        return STATUS_RESTRICTED

    # ── 记录操作 ─────────────────────────────────────────────
    def record(
        self,
        agent_name: str,
        report_file: str,
        gate_script: str,
        gate_score: str,
        gate_verdict: str,
        audit_patch_file: str,
        audit_gate_score: str,
        audit_gate_verdict: str,
        violations: Optional[list[str]] = None,
        notes: str = "",
    ) -> AuditRecord:
        """记录一次完整审计。"""
        today = datetime.now().strftime("%Y-%m-%d")
        base_points = self.verdict_to_points(audit_gate_verdict)
        record_obj = AuditRecord(
            date=today,
            agent_name=agent_name,
            report_file=report_file,
            gate_script=gate_script,
            gate_score=gate_score,
            gate_verdict=gate_verdict,
            audit_patch_file=audit_patch_file,
            audit_gate_score=audit_gate_score,
            audit_gate_verdict=audit_gate_verdict,
            violations=violations or [],
            points_delta=base_points,
            notes=notes,
        )
        self.db.append(record_obj)
        return record_obj

    def penalize(
        self,
        agent_name: str,
        reason: str,
        points: int,
        notes: str = "",
    ) -> AuditRecord:
        """标记违规并追加扣分记录。"""
        today = datetime.now().strftime("%Y-%m-%d")
        record_obj = AuditRecord(
            date=today,
            agent_name=agent_name,
            report_file="",
            gate_script="",
            gate_score="",
            gate_verdict="",
            audit_patch_file="",
            audit_gate_score="",
            audit_gate_verdict="PENALIZE",
            violations=[reason],
            points_delta=points,
            notes=notes or f"违规扣分: {reason}",
        )
        self.db.append(record_obj)
        return record_obj

    # ── 统计与查询 ───────────────────────────────────────────
    def agent_stats(self, agent_name: str) -> dict[str, Any]:
        """计算单个Agent的完整统计信息。"""
        records = self.db.get_agent_records(agent_name)
        if not records:
            return {
                "agent_name": agent_name,
                "total_records": 0,
                "cumulative_score": 0,
                "status": STATUS_NORMAL,
                "pass_count": 0,
                "warning_count": 0,
                "fail_count": 0,
                "consecutive_fail": 0,
                "recent_n_avg": 0.0,
                "history": [],
            }

        cumulative = sum(r["points_delta"] for r in records)
        status = self.cumulative_status(cumulative)

        # 裁决次数统计（仅统计有 audit_gate_verdict 的记录）
        pass_count = sum(
            1 for r in records if r.get("audit_gate_verdict", "").upper() == "PASS"
        )
        warning_count = sum(
            1 for r in records if r.get("audit_gate_verdict", "").upper() == "WARNING"
        )
        fail_count = sum(
            1 for r in records if r.get("audit_gate_verdict", "").upper() == "FAIL"
        )

        # 连续FAIL检测
        consecutive_fail = 0
        for r in reversed(records):
            if r.get("audit_gate_verdict", "").upper() == "FAIL":
                consecutive_fail += 1
            elif r.get("audit_gate_verdict", "").upper() in ("PASS", "WARNING"):
                break
            # PENALIZE 记录不影响连续FAIL计数

        # 最近N次平均分（默认最近10次，含PENALIZE）
        recent_n = records[-10:]
        recent_avg = (
            sum(r["points_delta"] for r in recent_n) / len(recent_n)
            if recent_n
            else 0.0
        )

        # 历史累计序列
        running = 0
        history = []
        for r in records:
            running += r["points_delta"]
            history.append(
                {
                    "date": r["date"],
                    "patch": r["audit_patch_file"],
                    "score": r["audit_gate_score"],
                    "verdict": r["audit_gate_verdict"],
                    "delta": r["points_delta"],
                    "cumulative": running,
                }
            )

        return {
            "agent_name": agent_name,
            "total_records": len(records),
            "cumulative_score": cumulative,
            "status": status,
            "pass_count": pass_count,
            "warning_count": warning_count,
            "fail_count": fail_count,
            "consecutive_fail": consecutive_fail,
            "recent_n_avg": round(recent_avg, 2),
            "history": history,
        }

    def all_agent_names(self) -> list[str]:
        """返回所有出现过的 Agent 名称列表。"""
        records = self.db.get_all_records()
        return sorted({r["agent_name"] for r in records})

    # ── 预警检测 ─────────────────────────────────────────────
    def check_alerts(self, stats: dict[str, Any]) -> list[str]:
        """根据统计信息生成预警列表。"""
        alerts: list[str] = []
        score = stats["cumulative_score"]
        consecutive = stats["consecutive_fail"]

        if score < 0:
            alerts.append(ALERT_NEGATIVE)
        if consecutive >= 3:
            alerts.append(ALERT_CONSECUTIVE_FAIL)
        if score <= -4:
            alerts.append(ALERT_RESTRICTED)
        return alerts

    # ── 报告生成 ─────────────────────────────────────────────
    def generate_report(self) -> str:
        """生成所有 Agent 的评分档案报告（纯文本）。"""
        lines: list[str] = []
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines.append("=" * 60)
        lines.append("           审计Agent评分档案")
        lines.append("=" * 60)
        lines.append(f"生成时间: {now}")
        lines.append("")

        agents = self.all_agent_names()
        if not agents:
            lines.append("暂无审计记录。")
            return "\n".join(lines)

        for agent in agents:
            stats = self.agent_stats(agent)
            lines.append(f"Agent: {agent}")
            lines.append(f"  累计评分: {stats['cumulative_score']}")
            lines.append(f"  等级状态: {stats['status']}")
            lines.append(
                f"  裁决统计: PASS={stats['pass_count']}  WARNING={stats['warning_count']}  FAIL={stats['fail_count']}"
            )
            lines.append(f"  最近10次平均分: {stats['recent_n_avg']}")

            alerts = self.check_alerts(stats)
            if alerts:
                lines.append("  [WARN] 预警:")
                for alert in alerts:
                    lines.append(f"     {alert}")

            lines.append("  历史记录:")
            if stats["history"]:
                lines.append(
                    "    {:12} | {:20} | {:10} | {:7} | {:^5} | {:^8}".format(
                        "日期", "Patch文件", "审计分数", "裁决", "变化", "累计"
                    )
                )
                for h in stats["history"]:
                    patch_name = Path(h["patch"]).name if h["patch"] else "-"
                    lines.append(
                        "    {:12} | {:20} | {:10} | {:7} | {:+3} | {:+8}".format(
                            h["date"],
                            patch_name[:20],
                            h["score"],
                            h["verdict"],
                            h["delta"],
                            h["cumulative"],
                        )
                    )
            else:
                lines.append("    （无）")
            lines.append("")

        lines.append("=" * 60)
        lines.append("End of Report")
        return "\n".join(lines)

    def generate_agent_report(self, agent_name: str) -> str:
        """生成单个 Agent 的评分档案报告。"""
        stats = self.agent_stats(agent_name)
        lines: list[str] = []
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines.append("=" * 60)
        lines.append(f"         Agent 评分档案: {agent_name}")
        lines.append("=" * 60)
        lines.append(f"生成时间: {now}")
        lines.append("")
        lines.append(f"累计评分: {stats['cumulative_score']}")
        lines.append(f"等级状态: {stats['status']}")
        lines.append(
            f"裁决统计: PASS={stats['pass_count']}  WARNING={stats['warning_count']}  FAIL={stats['fail_count']}"
        )
        lines.append(f"最近10次平均分: {stats['recent_n_avg']}")
        lines.append(f"连续FAIL次数: {stats['consecutive_fail']}")

        alerts = self.check_alerts(stats)
        if alerts:
            lines.append("")
            lines.append("[WARN] 预警:")
            for alert in alerts:
                lines.append(f"   {alert}")

        lines.append("")
        lines.append("历史记录:")
        if stats["history"]:
            lines.append(
                "{:12} | {:20} | {:10} | {:7} | {:^5} | {:^8}".format(
                    "日期", "Patch文件", "审计分数", "裁决", "变化", "累计"
                )
            )
            for h in stats["history"]:
                patch_name = Path(h["patch"]).name if h["patch"] else "-"
                lines.append(
                    "{:12} | {:20} | {:10} | {:7} | {:+3} | {:+8}".format(
                        h["date"],
                        patch_name[:20],
                        h["score"],
                        h["verdict"],
                        h["delta"],
                        h["cumulative"],
                    )
                )
        else:
            lines.append("（无记录）")
        lines.append("")
        lines.append("=" * 60)
        return "\n".join(lines)

    # ── 导出 ─────────────────────────────────────────────────
    def export_csv(self, output_path: Path) -> None:
        """导出所有记录为 CSV。"""
        records = self.db.get_all_records()
        if not records:
            print("[WARN] 无记录可导出。")
            return

        fieldnames = [
            "date",
            "agent_name",
            "report_file",
            "gate_script",
            "gate_score",
            "gate_verdict",
            "audit_patch_file",
            "audit_gate_score",
            "audit_gate_verdict",
            "violations",
            "points_delta",
            "notes",
        ]

        with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in records:
                row = dict(r)
                row["violations"] = ";".join(row.get("violations", []))
                writer.writerow(row)
        print(f"[OK] CSV 已导出至: {output_path}")


# ──────────────────────────────────────────────────────────────
# CLI 接口
# ──────────────────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="审计Agent评分档案长期追踪系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 记录一次审计
  python audit_scorecard.py record --agent stock-picker --report report.md --gate-script q3.py --gate-score 16/18 --gate-verdict PASS --audit-patch patch.md --audit-score 5/6 --audit-verdict PASS

  # 查询状态
  python audit_scorecard.py status --agent stock-picker

  # 生成总报告
  python audit_scorecard.py report

  # 标记违规
  python audit_scorecard.py penalize --agent stock-picker --reason "虚假Fresh Context" --points -1

  # 导出 CSV
  python audit_scorecard.py export --output audit_records.csv
        """,
    )
    sub = parser.add_subparsers(dest="command", help="可用命令")

    # ── record ─────────────────────────────────────────────
    cmd_record = sub.add_parser("record", help="记录一次审计")
    cmd_record.add_argument("--agent", required=True, help="Agent名称")
    cmd_record.add_argument("--report", required=True, help="报告文件名")
    cmd_record.add_argument("--gate-script", default="", help="门控脚本名")
    cmd_record.add_argument("--gate-score", default="", help="门控原始分数")
    cmd_record.add_argument("--gate-verdict", default="", help="门控原始裁决")
    cmd_record.add_argument("--audit-patch", required=True, help="审计补丁文件")
    cmd_record.add_argument("--audit-score", required=True, help="审计门控分数")
    cmd_record.add_argument("--audit-verdict", required=True, help="审计门控裁决 (PASS/WARNING/FAIL)")
    cmd_record.add_argument("--violations", nargs="*", default=[], help="违规列表")
    cmd_record.add_argument("--notes", default="", help="备注")

    # ── status ─────────────────────────────────────────────
    cmd_status = sub.add_parser("status", help="查询Agent状态")
    cmd_status.add_argument("--agent", required=True, help="Agent名称")

    # ── report ─────────────────────────────────────────────
    cmd_report = sub.add_parser("report", help="生成评分报告")
    cmd_report.add_argument("--agent", help="指定Agent（不指定则输出全部）")
    cmd_report.add_argument("--output", help="输出到文件（默认 stdout）")

    # ── penalize ───────────────────────────────────────────
    cmd_penalize = sub.add_parser("penalize", help="标记违规并扣分")
    cmd_penalize.add_argument("--agent", required=True, help="Agent名称")
    cmd_penalize.add_argument("--reason", required=True, help="违规原因")
    cmd_penalize.add_argument("--points", type=int, required=True, help="扣分值（负整数）")
    cmd_penalize.add_argument("--notes", default="", help="备注")

    # ── export ─────────────────────────────────────────────
    cmd_export = sub.add_parser("export", help="导出记录")
    cmd_export.add_argument("--format", choices=["csv"], default="csv", help="导出格式")
    cmd_export.add_argument("--output", required=True, help="输出文件路径")

    # ── reset ──────────────────────────────────────────────
    cmd_reset = sub.add_parser("reset", help="清空数据库（谨慎！）")

    return parser


def handle_record(args: argparse.Namespace, scorecard: AuditScorecard) -> int:
    record = scorecard.record(
        agent_name=args.agent,
        report_file=args.report,
        gate_script=args.gate_script,
        gate_score=args.gate_score,
        gate_verdict=args.gate_verdict,
        audit_patch_file=args.audit_patch,
        audit_gate_score=args.audit_score,
        audit_gate_verdict=args.audit_verdict,
        violations=args.violations,
        notes=args.notes,
    )
    stats = scorecard.agent_stats(args.agent)
    alerts = scorecard.check_alerts(stats)

    print(f"[OK] 审计记录已保存。")
    print(f"     Agent: {args.agent}")
    print(f"     日期: {record['date']}")
    print(f"     审计分数: {record['audit_gate_score']} → {record['audit_gate_verdict']}")
    print(f"     得分变化: {record['points_delta']:+.0f}")
    print(f"     累计评分: {stats['cumulative_score']}")
    print(f"     等级状态: {stats['status']}")
    if alerts:
        print("     [WARN] 预警:")
        for a in alerts:
            print(f"        {a}")
    return 0


def handle_status(args: argparse.Namespace, scorecard: AuditScorecard) -> int:
    stats = scorecard.agent_stats(args.agent)
    if stats["total_records"] == 0:
        print(f"[INFO] Agent '{args.agent}' 暂无审计记录。")
        return 0

    print(f"Agent: {args.agent}")
    print(f"  累计评分: {stats['cumulative_score']}")
    print(f"  等级状态: {stats['status']}")
    print(f"  PASS: {stats['pass_count']}  WARNING: {stats['warning_count']}  FAIL: {stats['fail_count']}")
    print(f"  连续FAIL: {stats['consecutive_fail']}")
    print(f"  最近10次平均分: {stats['recent_n_avg']}")

    alerts = scorecard.check_alerts(stats)
    if alerts:
        print("  [WARN] 预警:")
        for a in alerts:
            print(f"     {a}")
    return 0


def handle_report(args: argparse.Namespace, scorecard: AuditScorecard) -> int:
    if args.agent:
        text = scorecard.generate_agent_report(args.agent)
    else:
        text = scorecard.generate_report()

    if args.output:
        out_path = Path(args.output)
        out_path.write_text(text, encoding="utf-8")
        print(f"[OK] 报告已保存至: {out_path}")
    else:
        print(text)
    return 0


def handle_penalize(args: argparse.Namespace, scorecard: AuditScorecard) -> int:
    record = scorecard.penalize(
        agent_name=args.agent,
        reason=args.reason,
        points=args.points,
        notes=args.notes,
    )
    stats = scorecard.agent_stats(args.agent)
    alerts = scorecard.check_alerts(stats)

    print(f"[OK] 违规记录已保存。")
    print(f"     Agent: {args.agent}")
    print(f"     原因: {args.reason}")
    print(f"     扣分: {args.points}")
    print(f"     累计评分: {stats['cumulative_score']}")
    print(f"     等级状态: {stats['status']}")
    if alerts:
        print("     [WARN] 预警:")
        for a in alerts:
            print(f"        {a}")
    return 0


def handle_export(args: argparse.Namespace, scorecard: AuditScorecard) -> int:
    output_path = Path(args.output)
    scorecard.export_csv(output_path)
    return 0


def handle_reset(args: argparse.Namespace, scorecard: AuditScorecard) -> int:
    scorecard.db.reset()
    print("[OK] 数据库已清空。")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 1

    scorecard = AuditScorecard()

    handlers: dict[str, Any] = {
        "record": handle_record,
        "status": handle_status,
        "report": handle_report,
        "penalize": handle_penalize,
        "export": handle_export,
        "reset": handle_reset,
    }

    handler = handlers.get(args.command)
    if handler is None:
        parser.print_help()
        return 1

    return handler(args, scorecard)


if __name__ == "__main__":
    sys.exit(main())
