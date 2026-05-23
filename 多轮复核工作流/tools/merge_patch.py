#!/usr/bin/env python3
"""
merge_patch.py — 补丁合并视图生成器 (V5.1)

将已批准的增量补丁应用到原文档，生成"带审计标注"的合并视图。
原文保持不变，合并视图用于最终发布。

用法:
    python merge_patch.py \
        --original "报告/2026-05-20/个股深度筛选与推荐_20260520.md" \
        --patches "报告/2026-05-20/patches/Q3_patch_20260520.md" \
        --output "报告/2026-05-20/个股深度筛选与推荐_20260520_已审计.md"
"""

from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path
from typing import Any


def parse_patch_file(patch_path: str) -> dict:
    """解析补丁文件，提取Frontmatter和修正项"""
    text = Path(patch_path).read_text(encoding="utf-8")
    
    # 提取Frontmatter
    fm_match = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    frontmatter = {}
    if fm_match:
        for line in fm_match.group(1).strip().split("\n"):
            if ":" in line:
                key, val = line.split(":", 1)
                frontmatter[key.strip()] = val.strip().strip('"').strip("'")
    
    # 提取修正项
    corrections = []
    sections = re.split(r"\n### .+?修正\d+：", text)
    for section in sections[1:]:  # 跳过第一个（是标题前的内容）
        lines = section.strip().split("\n")
        title = lines[0].strip() if lines else "未命名"
        
        corr = {"title": title}
        for line in lines:
            if line.startswith("- **原文**:"):
                corr["original"] = line.replace("- **原文**:", "").strip().strip("> ")
            elif line.startswith("- **修正为**:"):
                corr["corrected"] = line.replace("- **修正为**:", "").strip().strip("> ")
            elif line.startswith("- **修正理由**:"):
                corr["reason"] = line.replace("- **修正理由**:", "").strip()
            elif line.startswith("- **位置**:"):
                corr["location"] = line.replace("- **位置**:", "").strip().strip("`")
            elif line.startswith("- **严重程度**:"):
                corr["severity"] = line.replace("- **严重程度**:", "").strip()
        corrections.append(corr)
    
    return {
        "frontmatter": frontmatter,
        "corrections": corrections,
        "raw_text": text,
    }


def generate_merge_view(original_path: str, patch_paths: list[str]) -> str:
    """
    生成合并视图：原文 + 补丁标注
    
    策略：
    1. 原文内容基本保持不变
    2. 在文档开头添加"审计状态摘要"
    3. 在相关章节末尾添加"[审计修正]"标注（不侵入正文）
    4. 文末附加"审计修正日志"
    """
    original_text = Path(original_path).read_text(encoding="utf-8")
    
    patches = [parse_patch_file(p) for p in patch_paths]
    
    # 收集所有修正项
    all_corrections = []
    for patch in patches:
        all_corrections.extend(patch["corrections"])
    
    # 按严重程度排序
    severity_rank = {"致命": 0, "重大": 1, "重要": 2, "一般": 3, "提示": 4}
    all_corrections.sort(key=lambda c: severity_rank.get(c.get("severity", "一般"), 99))
    
    lines = []
    
    # 审计状态摘要（插入文档开头）
    lines.append("---")
    lines.append("audit_status: reviewed")
    lines.append(f"audit_date: {datetime.now().strftime('%Y-%m-%d')}")
    lines.append(f"patch_count: {len(patches)}")
    lines.append(f"correction_count: {len(all_corrections)}")
    lines.append("---")
    lines.append("")
    
    # 保留原标题
    title_match = re.match(r"^(# .+?\n)", original_text)
    if title_match:
        lines.append(title_match.group(1).strip())
        lines.append("")
    
    # 添加审计状态横幅
    fatal_count = sum(1 for c in all_corrections if c.get("severity") == "致命")
    major_count = sum(1 for c in all_corrections if c.get("severity") == "重大")
    
    lines.append("> ⚠️ **本文档已审计**")
    if fatal_count > 0:
        lines.append(f"> 🔴 发现 {fatal_count} 项致命修正")
    if major_count > 0:
        lines.append(f"> 🟠 发现 {major_count} 项重大修正")
    if fatal_count == 0 and major_count == 0:
        lines.append("> ✅ 未发现致命或重大修正")
    lines.append(f"> 📋 审计补丁: {', '.join(Path(p).name for p in patch_paths)}")
    lines.append("")
    lines.append("---")
    lines.append("")
    
    # 保留原文主体
    body = original_text
    if title_match:
        body = body[title_match.end():]
    
    # 在原文各章节后插入审计标注
    # 策略：查找章节标题，如果该章节有对应的修正项，在章节末尾添加标注
    for corr in all_corrections:
        location = corr.get("location", "")
        if not location:
            continue
        
        # 尝试在原文中找到对应位置
        # 简单策略：如果location匹配某个章节标题，在该章节后添加标注
        pattern = rf"(## .{{0,50}}{re.escape(location[:20])}.{{0,50}}\n(?:.*?(?=\n## |\Z)))"
        match = re.search(pattern, body, re.DOTALL | re.IGNORECASE)
        
        if match:
            section_end = match.end()
            annotation = f"\n\n> **[审计修正]** {corr.get('title', '')}"
            if corr.get("reason"):
                annotation += f" — {corr['reason'][:80]}"
            annotation += f" `[严重程度: {corr.get('severity', '未标注')}]`\n"
            body = body[:section_end] + annotation + body[section_end:]
    
    lines.append(body.strip())
    lines.append("")
    
    # 文末附加审计修正日志
    lines.append("---")
    lines.append("")
    lines.append("## 附录：审计修正日志")
    lines.append("")
    lines.append("| 序号 | 严重程度 | 修正项 | 原文 | 修正后 | 理由 | 来源补丁 |")
    lines.append("|------|----------|--------|------|--------|------|----------|")
    
    for i, corr in enumerate(all_corrections, 1):
        sev_icon = {"致命": "🔴", "重大": "🟠", "重要": "🟡", "一般": "🟢"}.get(corr.get("severity"), "⚪")
        original = corr.get("original", "—")[:30] + "..." if len(corr.get("original", "")) > 30 else corr.get("original", "—")
        corrected = corr.get("corrected", "—")[:30] + "..." if len(corr.get("corrected", "")) > 30 else corr.get("corrected", "—")
        reason = corr.get("reason", "—")[:40] + "..." if len(corr.get("reason", "")) > 40 else corr.get("reason", "—")
        lines.append(f"| {i} | {sev_icon} {corr.get('severity', '—')} | {corr.get('title', '—')} | {original} | {corrected} | {reason} | — |")
    
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("> **免责声明**：本文档经审计层复核，修正了原文中的部分错误。但审计本身也有局限，所有结论仍属模型内部推导，不构成投资建议。")
    
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="补丁合并视图生成器")
    parser.add_argument("--original", required=True, help="原文档路径")
    parser.add_argument("--patches", required=True, nargs="+", help="补丁文件路径（可多个）")
    parser.add_argument("--output", required=True, help="合并视图输出路径")
    parser.add_argument("--approve-all", action="store_true", help="自动将所有pending补丁标记为approved")
    
    args = parser.parse_args()
    
    merged = generate_merge_view(args.original, args.patches)
    
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(merged, encoding="utf-8")
    
    print(f"✅ 合并视图已生成: {args.output}")
    print(f"   原文: {args.original}")
    print(f"   补丁: {len(args.patches)} 个")


if __name__ == "__main__":
    main()
