#!/usr/bin/env python3
"""
patch_generator.py — 增量补丁生成器 (V5.1)

根据审计发现自动生成补丁文件，替代直接修改原文档。
每个补丁独立存在，携带修改理由、来源审计轮次、影响评估。

用法:
    python patch_generator.py \
        --audit-findings "q3_round3_findings.json" \
        --target-doc "报告/2026-05-20/个股深度筛选与推荐_20260520.md" \
        --output "报告/2026-05-20/patches/Q3_patch_20260520.md"
"""

from __future__ import annotations

import argparse
import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any


SEVERITY_ORDER = {"致命": 0, "重大": 1, "重要": 2, "一般": 3, "提示": 4}


def generate_patch_id(q_stage: str, date_str: str) -> str:
    """生成补丁唯一ID"""
    short_uuid = uuid.uuid4().hex[:6]
    return f"{q_stage}_{date_str.replace('-', '')}_p{short_uuid}"


def severity_sort_key(finding: dict) -> int:
    """按严重程度排序"""
    return SEVERITY_ORDER.get(finding.get("severity", "一般"), 99)


def generate_patch(
    audit_findings: list[dict],
    target_doc: str,
    q_stage: str,
    patch_id: str | None = None,
    source_audit: str = "",
) -> str:
    """
    根据审计发现列表生成补丁文件内容
    
    Args:
        audit_findings: 审计发现列表，每项为dict，含severity/title/location/original_text/corrected_text/reason
        target_doc: 被补丁的目标文档路径
        q_stage: Q阶段标识（Q1/Q2/Q3/Q4/Q5）
        patch_id: 补丁ID（None则自动生成）
        source_audit: 来源审计轮次描述
    
    Returns:
        Markdown格式的补丁文件内容
    """
    date_str = datetime.now().strftime("%Y-%m-%d")
    if patch_id is None:
        patch_id = generate_patch_id(q_stage, date_str)
    
    lines = []
    lines.append("---")
    lines.append(f"patch_id: \"{patch_id}\"")
    lines.append(f"target_doc: \"{target_doc}\"")
    lines.append(f"q_stage: \"{q_stage}\"")
    lines.append(f"source_audit: \"{source_audit}\"")
    lines.append(f"created_at: \"{date_str}\"")
    lines.append("status: pending  # pending / approved / modified / rejected")
    lines.append("approved_by: \"\"")
    lines.append("approved_at: \"\"")
    lines.append("---")
    lines.append("")
    lines.append(f"# {q_stage} 审计补丁 — {patch_id}")
    lines.append("")
    lines.append(f"> **目标文档**: `{target_doc}`  ")
    lines.append(f"> **来源审计**: {source_audit}  ")
    lines.append(f"> **生成时间**: {date_str}  ")
    lines.append("> **状态**: ⏳ 待审核  ")
    lines.append("")
    
    # 按严重程度排序
    sorted_findings = sorted(audit_findings, key=severity_sort_key)
    
    # 修正项（致命+重大+重要）
    corrections = [f for f in sorted_findings if f.get("severity") in ("致命", "重大", "重要")]
    if corrections:
        lines.append("## 必须修正项")
        lines.append("")
        for i, finding in enumerate(corrections, 1):
            severity_icon = {"致命": "🔴", "重大": "🟠", "重要": "🟡"}.get(finding["severity"], "⚪")
            lines.append(f"### {severity_icon} 修正{i}：{finding.get('title', '未命名')}")
            lines.append("")
            lines.append(f"- **严重程度**: {finding.get('severity', '未标注')}")
            lines.append(f"- **位置**: `{finding.get('location', '未指定')}`")
            lines.append(f"- **原文**:")
            lines.append(f"  > {finding.get('original_text', '未提供')}")
            lines.append(f"- **修正为**:")
            lines.append(f"  > {finding.get('corrected_text', '未提供')}")
            lines.append(f"- **修正理由**: {finding.get('reason', '未提供')}")
            lines.append(f"- **来源审计**: {finding.get('source_audit', source_audit)}")
            if finding.get("impact"):
                lines.append(f"- **影响评估**: {finding['impact']}")
            lines.append("")
    
    # 建议项（一般+提示）
    suggestions = [f for f in sorted_findings if f.get("severity") in ("一般", "提示")]
    if suggestions:
        lines.append("## 建议项（可选修正）")
        lines.append("")
        for i, finding in enumerate(suggestions, 1):
            lines.append(f"### 🟢 建议{i}：{finding.get('title', '未命名')}")
            lines.append("")
            lines.append(f"- **严重程度**: {finding.get('severity', '一般')}")
            lines.append(f"- **位置**: `{finding.get('location', '未指定')}`")
            lines.append(f"- **说明**: {finding.get('reason', '未提供')}")
            if finding.get("corrected_text"):
                lines.append(f"- **参考修正**: {finding['corrected_text']}")
            lines.append("")
    
    # 待验证项（数据来源待确认）
    unverified = [f for f in sorted_findings if f.get("severity") == "待验证"]
    if unverified:
        lines.append("## 待验证项（需进一步核实）")
        lines.append("")
        for i, finding in enumerate(unverified, 1):
            lines.append(f"### ❓ 待验证{i}：{finding.get('title', '未命名')}")
            lines.append("")
            lines.append(f"- **位置**: `{finding.get('location', '未指定')}`")
            lines.append(f"- **说明**: {finding.get('reason', '未提供')}")
            lines.append(f"- **建议动作**: {finding.get('suggested_action', '搜索年报/公告原文确认')}")
            lines.append("")
    
    # 未修正项（审计发现但决定不修正，需说明理由）
    lines.append("## 未修正项（保留但标注）")
    lines.append("")
    lines.append("_（审核时填写：哪些审计发现被主动决定不修正，以及理由）_")
    lines.append("")
    lines.append("| 发现 | 不修正理由 | 风险承担方 |")
    lines.append("|------|-----------|-----------|")
    lines.append("| — | — | — |")
    lines.append("")
    
    # 补丁审核记录区
    lines.append("---")
    lines.append("")
    lines.append("## 补丁审核记录")
    lines.append("")
    lines.append("| 时间 | 审核人 | 动作 | 说明 |")
    lines.append("|------|--------|------|------|")
    lines.append(f"| {date_str} | 系统 | 生成 | 自动从审计发现生成 |")
    lines.append("| — | — | — | — |")
    lines.append("")
    
    return "\n".join(lines)


def parse_audit_findings_from_markdown(audit_report_path: str) -> list[dict]:
    """
    从审计报告的Markdown中提取关键发现表格
    
    期望表格格式：
    | 等级 | 问题 | 涉及板块 | 估值影响 |
    """
    findings = []
    text = Path(audit_report_path).read_text(encoding="utf-8")
    
    # 查找关键发现表格
    tables = re.findall(
        r'\|\s*等级\s*\|.*?\n\|[-\s|]+\n((?:\|.*?\n)+)',
        text,
        re.IGNORECASE | re.DOTALL
    )
    
    for table_text in tables:
        for line in table_text.strip().split("\n"):
            if not line.strip() or not line.startswith("|"):
                continue
            cells = [c.strip() for c in line.split("|") if c.strip()]
            if len(cells) >= 3:
                severity = cells[0]
                if severity in SEVERITY_ORDER:
                    findings.append({
                        "severity": severity,
                        "title": cells[1] if len(cells) > 1 else "未命名",
                        "location": cells[2] if len(cells) > 2 else "未指定",
                        "reason": cells[3] if len(cells) > 3 else "",
                        "original_text": "",
                        "corrected_text": "",
                        "source_audit": Path(audit_report_path).stem,
                    })
    
    return findings


def main():
    parser = argparse.ArgumentParser(description="增量补丁生成器")
    parser.add_argument("--audit-findings", help="审计发现JSON文件路径（或审计报告Markdown路径）")
    parser.add_argument("--target-doc", required=True, help="被补丁的目标文档路径")
    parser.add_argument("--q-stage", required=True, choices=["Q1", "Q2", "Q3", "Q4", "Q5"], help="Q阶段")
    parser.add_argument("--source-audit", default="", help="来源审计轮次描述")
    parser.add_argument("--output", required=True, help="补丁文件输出路径")
    parser.add_argument("--from-markdown", action="store_true", help="从Markdown审计报告自动提取发现")
    
    args = parser.parse_args()
    
    if args.from_markdown and args.audit_findings:
        findings = parse_audit_findings_from_markdown(args.audit_findings)
    elif args.audit_findings:
        with open(args.audit_findings, "r", encoding="utf-8") as f:
            findings = json.load(f)
    else:
        # 从stdin读取JSON
        import sys
        findings = json.load(sys.stdin)
    
    patch_content = generate_patch(
        audit_findings=findings,
        target_doc=args.target_doc,
        q_stage=args.q_stage,
        source_audit=args.source_audit,
    )
    
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(patch_content, encoding="utf-8")
    
    correction_count = sum(1 for f in findings if f.get("severity") in ("致命", "重大", "重要"))
    suggestion_count = sum(1 for f in findings if f.get("severity") in ("一般", "提示"))
    
    print(f"✅ 补丁已生成: {args.output}")
    print(f"   必须修正: {correction_count} 项")
    print(f"   可选建议: {suggestion_count} 项")
    print(f"   目标文档: {args.target_doc}")


if __name__ == "__main__":
    main()
