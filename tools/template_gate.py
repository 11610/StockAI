#!/usr/bin/env python3
"""
模板门控引擎 — "马夫的鞭子"

角色定位:
  1. 模板合规检查: LLM输出是否符合模板要求（强制章节/禁止项/执行证据）
  2. 执行纪律检查: 是否联网/是否多轮复核/是否分部输出/是否反向审核
  3. 自动执行: LLM每输出一个Tier/Step后自动运行
  4. 即时反馈: FAIL则返回具体错误，让LLM重做该部分

用法:
    # 自动识别报告类型并运行对应模板检查
    python tools/template_gate.py 报告/2026-05-22/指数方向预测_xxx.md

    # 强制指定模板
    python tools/template_gate.py 报告/2026-05-22/xxx.md --template Q1

    # 仅检查执行纪律
    python tools/template_gate.py 报告/2026-05-22/xxx.md --discipline-only

    # JSON输出（供自动化调用）
    python tools/template_gate.py 报告/2026-05-22/xxx.md --json

返回码:
    0 = PASS
    1 = FAIL（必须重做）
    2 = WARNING（建议改进，但不阻塞）
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path("D:/StockAI")
TEMPLATE_DIR = PROJECT_ROOT / "模板"


# ============================================================================
# 数据模型
# ============================================================================

@dataclass
class GateResult:
    name: str
    status: str  # PASS / FAIL / WARNING
    message: str
    detail: str = ""

    def to_dict(self) -> dict:
        return {"name": self.name, "status": self.status, "message": self.message, "detail": self.detail}


@dataclass
class GateReport:
    file: str
    template: str
    overall: str  # PASS / FAIL / WARNING
    results: list[GateResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "file": self.file,
            "template": self.template,
            "overall": self.overall,
            "results": [r.to_dict() for r in self.results],
            "pass_count": sum(1 for r in self.results if r.status == "PASS"),
            "fail_count": sum(1 for r in self.results if r.status == "FAIL"),
            "warn_count": sum(1 for r in self.results if r.status == "WARNING"),
        }


# ============================================================================
# 模板定义（从模板文件提取的核心检查点）
# ============================================================================

TEMPLATE_RULES = {
    "Q1": {
        "name": "Q1_宏观方向",
        "file": "Q1_宏观方向_标准模板.md",
        "identify": ["指数方向预测", "五维融合深度分析"],
        "required_sections": [
            "Step 1",
            "Step 2",
            "Step 3",
            "Step 4",
        ],
        "section_patterns": {
            "Step 1": r"Step\s*1.*数据基座|数据基座|五维数据收集",
            "Step 2": r"Step\s*2.*五维|五维框架|知识库框架融合",
            "Step 3": r"Step\s*3.*审计|V5\.1|审计增强",
            "Step 4": r"Step\s*4.*方向|指数方向|最终结论|支撑压力",
        },
        "required_elements": [
            ("执行证据块", r"执行证据[：:\s#]|执行证据\n"),
            ("假设锚定表", r"假设锚定[表\s]|假设.*锚定"),
            ("红队看空理由", r"红队[看看空]|看空理由|反向论证"),
            ("敏感性分析", r"敏感性[分析\s]|敏感性矩阵|翻转阈值"),
            ("支撑压力表格", r"支撑.*压力.*[|]|支撑[位力].*[|]|支撑位|压力位"),
            ("MacroScore", r"MacroScore|宏观评分|宏观得分|因子得分"),
            ("数据合规声明", r"数据合规[声明\s]|L1/L2/L3|合规声明"),
            ("完成承诺", r"完成承诺|audit_complete|<audit_complete>"),
        ],
        "discipline_checks": {
            "web_search": r"(search_queries|联网搜索|SearchWeb|FetchURL|L2\s*[搜索核实])\s*[：:=]\s*\d+|搜索\s*\d+\s*次",
            "multi_round": r"(sequentialthinking|深度思考|多轮复核|R[0-9]+轮|第[一二三四五]轮)",
            "incremental": r"(Step\s*\d+|Tier\s*\d+|分段生成|增量输出)",
            "reverse_audit": r"(红队|反向审核|反向审计|Fresh\s*Context|独立终审|audit_complete)",
        },
        "forbidden": [
            (r"(?:宏观数据|详见|参考).*前文", "用'详见前文'替代完整数据"),
            (r"(?:五维框架|投资框架|周期框架|财报验证|历史类比|宏观因子).*缺失|缺少.*框架", "五维框架任一缺失"),
            (r"(?:历史类比).*无.*共性|(?:历史类比).*无.*差异", "历史类比无共性/差异分析"),
            (r"(?:支撑压力).*(?:我觉得|大概|可能)", "支撑压力无计算过程仅用模糊表述"),
        ],
    },

    "Q2": {
        "name": "Q2_板块分析",
        "file": "Q2_板块分析_标准模板.md",
        "identify": ["板块分析", "五维评分"],
        "required_sections": [
            "一、宏观背景定位",
            "二、市场全景扫描",
            "三、五维评分详表",
            "四、候选板块深度分析",
            "五、排除板块简析",
            "六、候选排序与策略建议",
            "七、数据合规声明",
            "八、总结",
        ],
        "required_elements": [
            ("执行证据块", r"执行证据[：:]"),
            ("Q1结论引用", r"Q1.*结论|宏观评级.*承接|position_coefficient"),
            ("申万一级评分", r"申万一级|行业评分.*[|]"),
            ("候选板块深度分析", r"候选板块.*深度|四、候选板块"),
            ("排除板块", r"排除板块|五、排除"),
            ("策略建议", r"策略建议|仓位.*结构.*时间|观察点"),
            ("数据合规声明", r"数据合规[声明\s]|L1/L2/L3"),
            ("完成承诺", r"完成承诺|audit_complete|<audit_complete>"),
        ],
        "discipline_checks": {
            "web_search": r"(search_queries|联网搜索|SearchWeb|FetchURL|L2\s*[搜索核实])\s*[：:=]\s*\d+|搜索\s*\d+\s*次",
            "multi_round": r"(sequentialthinking|深度思考|多轮复核|R[0-9]+轮|第[一二三四五]轮)",
            "incremental": r"(Step\s*\d+|Tier\s*\d+|分段生成|增量输出|章节\s*\d+)",
            "reverse_audit": r"(红队|反向审核|反向审计|Fresh\s*Context|独立终审|audit_complete)",
        },
        "forbidden": [
            (r"(?:市场情绪|市场氛围).*一般|模糊|不(?:清|明)", "市场情绪只有模糊描述无具体数字"),
            (r"(?:短期强势延续|趋势向好).*无.*理论|(?:短期强势延续|趋势向好).*无.*供应链", "候选板块无五套理论融合和供应链分析"),
        ],
    },

    "Q3": {
        "name": "Q3_个股筛选",
        "file": "Q3_个股筛选_标准模板.md",
        "identify": ["个股深度筛选", "个股筛选与推荐"],
        "required_sections": [
            "Step 0：供应链瓶颈猎手",
            "Step 1：技术面+宏观周期初筛",
            "Step 2：行业周期阶段判断",
            "Step 3：财报与公告深读",
            "Step 4：故事可持续性检验",
            "Step 5：利润预测与目标市值",
            "Step 5.1：量化交易价格体系",
            "Step 6：基本面硬性门槛复核",
            "Step 7：综合评分与决策",
            "Step 8：策略总结与关键观察",
            "Step 9：数据合规声明",
        ],
        "required_elements": [
            ("执行证据块", r"执行证据[：:]"),
            ("BOM拆解", r"BOM|业务分部.*完整|上下游"),
            ("商业模式评级", r"商业模式.*评级|护城河|竞争格局"),
            ("利润预测算式", r"利润预测.*算式|净利润.*=|归母净利润.*="),
            ("利润重复计算检查", r"利润重复计算[检查清单声明]|重复计算.*检查"),
            ("三级买入价", r"三级买入|分批买入|建仓计划"),
            ("止损价", r"止损价|stop_loss|止损.*="),
            ("赔率工程", r"赔率|Odds|Upside.*Downside"),
            ("敏感性矩阵", r"敏感性.*矩阵|3×3|3x3"),
            ("F1-F6治理评分", r"F1-F6|治理评分|治理结构"),
            ("硬性门槛复核", r"硬性门槛|PE.*PB.*负债率"),
            ("数据合规声明", r"数据合规[声明\s]|L1/L2/L3"),
            ("完成承诺", r"完成承诺|audit_complete|<audit_complete>"),
        ],
        "discipline_checks": {
            "web_search": r"(search_queries|联网搜索|SearchWeb|FetchURL|L2\s*[搜索核实]|天眼查|企查查)\s*[：:=]\s*\d+|搜索\s*\d+\s*次",
            "multi_round": r"(sequentialthinking|深度思考|多轮复核|R[0-9]+轮|第[一二三四五]轮)",
            "incremental": r"(Step\s*\d[\.\d]*|分段生成|增量输出)",
            "reverse_audit": r"(红队|反向审核|反向审计|Fresh\s*Context|独立终审|audit_complete|利润重复计算.*检查)",
        },
        "forbidden": [
            (r"跳过.*BOM|无.*BOM.*拆解", "跳过BOM拆解"),
            (r"(?:利润预测|目标市值).*无.*算式|(?:利润预测|目标市值).*缺.*假设", "利润预测无完整算式或核心假设"),
            (r"(?:赔率|Odds).*只有.*数字|(?:赔率|Odds).*无.*公式", "赔率只写数字无完整公式链"),
        ],
    },

    "Q4": {
        "name": "Q4_风险审核",
        "file": "Q4_风险审核_标准模板_v2.md",
        "identify": ["个股风险审核", "风险审核报告"],
        "required_sections": [
            "Stage 1：硬性淘汰",
            "Stage 2：逻辑审计",
            "Stage 3：五道门控",
            "Stage 4：Fresh Context反向审计",
            "审核结论",
        ],
        "required_elements": [
            ("执行证据块", r"执行证据[：:]"),
            ("H1-H5淘汰表", r"H[1-5]|硬性淘汰|ST\*|跌停|负面新闻|主力走弱|治理风险"),
            ("事实锚定", r"事实锚定|可信度.*标注"),
            ("因果链审计", r"因果链|逻辑链"),
            ("情景建模", r"情景建模|乐观.*基准.*悲观|乐观/基准/悲观"),
            ("红队对抗", r"红队|反向论证|反驳.*理由"),
            ("决策矩阵", r"决策矩阵|五维度.*量化"),
            ("五道门控", r"五道门控|G[1-5]|搜索.*次|计算复现|横向一致性|年报引用|红队质疑"),
            ("Fresh Context", r"Fresh\s*Context|独立终审|反向审计"),
            ("风险警告", r"风险警告|风险提示"),
            ("完成承诺", r"完成承诺|audit_complete|<audit_complete>"),
        ],
        "discipline_checks": {
            "web_search": r"(search_queries|联网搜索|SearchWeb|FetchURL|L2\s*[搜索核实]|天眼查|企查查)\s*[：:=]\s*\d+|搜索\s*\d+\s*次",
            "multi_round": r"(sequentialthinking|深度思考|多轮复核|R[0-9]+轮|第[一二三四五]轮)",
            "incremental": r"(Stage\s*\d|Step\s*\d|分段生成|增量输出|模块[一二三四五六七八])",
            "reverse_audit": r"(红队|反向审核|反向审计|Fresh\s*Context|独立终审|audit_complete|五道门控)",
        },
        "forbidden": [
            (r"(?:情景建模|情景分析).*只有.*基准|(?:情景建模|情景分析).*无.*乐观|(?:情景建模|情景分析).*无.*悲观", "情景建模只有基准无乐观悲观"),
            (r"(?:事实锚定).*无.*可信度|(?:事实锚定).*无可信度", "事实锚定无可信度标注"),
            (r"(?:决策矩阵).*直接.*综合分|(?:决策矩阵).*无.*分项", "决策矩阵直接给综合分无分项"),
        ],
    },

}


# ============================================================================
# 检查器实现
# ============================================================================

def detect_template_type(report_text: str, filename: str) -> Optional[str]:
    """自动识别报告类型"""
    # 先根据文件名匹配
    lower_name = filename.lower()
    for key, rule in TEMPLATE_RULES.items():
        for ident in rule["identify"]:
            if ident.lower() in lower_name:
                return key

    # 再根据内容匹配
    for key, rule in TEMPLATE_RULES.items():
        score = 0
        for section in rule["required_sections"][:3]:
            if section in report_text:
                score += 1
        if score >= 2:
            return key

    return None


def check_required_sections(report_text: str, sections: list[str], section_patterns: dict[str, str] | None = None) -> list[GateResult]:
    """检查强制章节是否存在"""
    results = []
    for section in sections:
        found = False

        # 优先使用自定义模式（更灵活）
        if section_patterns and section in section_patterns:
            if re.search(section_patterns[section], report_text, re.IGNORECASE):
                found = True
        else:
            # 回退到通用匹配
            # 匹配 ## Step N 或 ## 第N步 等格式
            pat = re.escape(section)
            if re.search(rf"##\s*{pat}", report_text) or re.search(rf"#{pat}", report_text):
                found = True
            # 也检查去掉冒号后的标题
            section_no_colon = section.split("：")[0].split(":")[0].strip()
            if not found and section_no_colon != section:
                if re.search(rf"##\s*{re.escape(section_no_colon)}", report_text):
                    found = True

        status = "PASS" if found else "FAIL"
        results.append(GateResult(
            name=f"强制章节: {section}",
            status=status,
            message="已找到" if found else "缺失",
            detail="" if found else f"报告中未找到章节: {section}",
        ))
    return results


def check_required_elements(report_text: str, elements: list[tuple[str, str]]) -> list[GateResult]:
    """检查必要元素是否存在"""
    results = []
    for name, pattern in elements:
        found = bool(re.search(pattern, report_text, re.IGNORECASE))
        status = "PASS" if found else "FAIL"
        results.append(GateResult(
            name=f"必要元素: {name}",
            status=status,
            message="已找到" if found else "缺失",
            detail="" if found else f"未匹配到模式: {pattern[:50]}...",
        ))
    return results


def check_discipline(report_text: str, checks: dict[str, str]) -> list[GateResult]:
    """检查执行纪律"""
    results = []
    discipline_names = {
        "web_search": "联网查询",
        "multi_round": "多轮复核/深度思考",
        "incremental": "分部输出",
        "reverse_audit": "反向审核/红队",
    }

    for key, pattern in checks.items():
        found = bool(re.search(pattern, report_text, re.IGNORECASE))
        status = "PASS" if found else "FAIL"
        results.append(GateResult(
            name=f"执行纪律: {discipline_names.get(key, key)}",
            status=status,
            message="已发现证据" if found else "未找到证据",
            detail="" if found else f"报告中应包含联网搜索、多轮复核、分部输出或反向审核的相关标记",
        ))
    return results


def check_forbidden(report_text: str, forbidden: list[tuple[str, str]]) -> list[GateResult]:
    """检查禁止项"""
    results = []
    for pattern, description in forbidden:
        found = bool(re.search(pattern, report_text, re.IGNORECASE))
        status = "FAIL" if found else "PASS"
        results.append(GateResult(
            name=f"禁止项: {description}",
            status=status,
            message="触发禁止项" if found else "未触发",
            detail="" if not found else f"匹配到禁止模式，请修改",
        ))
    return results


def check_audit_complete(report_text: str) -> GateResult:
    """检查audit_complete标记"""
    found = "<audit_complete>" in report_text or "audit_complete" in report_text.lower()
    return GateResult(
        name="完成承诺: <audit_complete>",
        status="PASS" if found else "FAIL",
        message="已找到" if found else "缺失",
        detail="" if found else "报告末尾必须包含 <audit_complete> 或 完成承诺 标记",
    )


def run_gate(report_path: Path, template_key: Optional[str] = None, discipline_only: bool = False) -> GateReport:
    """运行完整门控检查"""
    report_text = report_path.read_text(encoding="utf-8", errors="replace")
    filename = report_path.name

    # 自动识别模板类型
    detected = template_key or detect_template_type(report_text, filename)
    if not detected:
        return GateReport(
            file=str(report_path),
            template="UNKNOWN",
            overall="FAIL",
            results=[GateResult("模板识别", "FAIL", "无法自动识别报告类型，请用 --template 指定")],
        )

    rule = TEMPLATE_RULES[detected]
    results: list[GateResult] = []

    # 1. 执行纪律检查（所有模板通用）
    results.extend(check_discipline(report_text, rule["discipline_checks"]))

    # 2. 完成承诺检查
    results.append(check_audit_complete(report_text))

    if not discipline_only:
        # 3. 强制章节检查
        section_patterns = rule.get("section_patterns")
        results.extend(check_required_sections(report_text, rule["required_sections"], section_patterns))

        # 4. 必要元素检查
        results.extend(check_required_elements(report_text, rule["required_elements"]))

        # 5. 禁止项检查
        results.extend(check_forbidden(report_text, rule["forbidden"]))

    # 判定总体结果
    fail_count = sum(1 for r in results if r.status == "FAIL")
    warn_count = sum(1 for r in results if r.status == "WARNING")

    if fail_count > 0:
        overall = "FAIL"
    elif warn_count > 0:
        overall = "WARNING"
    else:
        overall = "PASS"

    return GateReport(
        file=str(report_path),
        template=detected,
        overall=overall,
        results=results,
    )


def print_report(report: GateReport, json_output: bool = False):
    """输出检查报告"""
    if json_output:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return

    print("=" * 70)
    print(f"模板门控检查报告 — {report.template}")
    print(f"文件: {report.file}")
    print("=" * 70)

    for r in report.results:
        icon = {"PASS": "[PASS]", "FAIL": "[FAIL]", "WARNING": "[WARN]"}.get(r.status, "[?]")
        print(f"\n{icon} {r.name}")
        print(f"    结果: {r.message}")
        if r.detail:
            print(f"    详情: {r.detail}")

    print("\n" + "=" * 70)
    summary = report.to_dict()
    print(f"总计: {len(report.results)} 项 | PASS: {summary['pass_count']} | FAIL: {summary['fail_count']} | WARN: {summary['warn_count']}")

    if report.overall == "FAIL":
        print("\n[FAIL] 检查未通过，以下项目必须修复：")
        for r in report.results:
            if r.status == "FAIL":
                print(f"  - {r.name}: {r.message}")
        print("\n[ACTION] 请根据上述错误重做对应部分，修复后重新运行本脚本。")
    elif report.overall == "WARNING":
        print("\n[WARN] 检查通过，但有警告项建议改进。")
    else:
        print("\n[PASS] 全部通过，可以继续下一部分。")

    print("=" * 70)


def main():
    parser = argparse.ArgumentParser(
        description="模板门控引擎 — 马夫的鞭子",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python tools/template_gate.py 报告/2026-05-22/指数方向预测_xxx.md
  python tools/template_gate.py 报告/2026-05-22/xxx.md --template Q1
  python tools/template_gate.py 报告/2026-05-22/xxx.md --discipline-only
  python tools/template_gate.py 报告/2026-05-22/xxx.md --json
        """,
    )
    parser.add_argument("report", type=Path, help="报告文件路径")
    parser.add_argument("--template", choices=list(TEMPLATE_RULES.keys()), help="强制指定模板类型")
    parser.add_argument("--discipline-only", action="store_true", help="仅检查执行纪律（联网/复核/分部/反向）")
    parser.add_argument("--json", action="store_true", help="JSON格式输出")
    args = parser.parse_args()

    if not args.report.exists():
        print(f"[ERROR] 文件不存在: {args.report}")
        sys.exit(1)

    report = run_gate(args.report, args.template, args.discipline_only)
    print_report(report, args.json)

    # 返回码: 0=PASS, 1=FAIL, 2=WARNING
    if report.overall == "FAIL":
        sys.exit(1)
    elif report.overall == "WARNING":
        sys.exit(2)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
