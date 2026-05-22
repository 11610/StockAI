#!/usr/bin/env python3
"""
StockAI 报告质量门控运行器
用法: python tools/run_quality_gates.py <报告文件路径>
自动识别报告类型并运行对应V2门控
"""
import sys
import subprocess
from pathlib import Path

GATE_DIR = Path("D:/StockAI/审计/quality_gates")

# 报告类型映射
GATE_MAP = {
    'q1': ('quality_gate.py', 'Q1 宏观方向'),
    'q2': ('q2_sector_gate.py', 'Q2 板块分析'),
    'q3': ('q3_stock_gate_v2.py', 'Q3 个股筛选'),
    'q4': ('q4_review_gate_v2.py', 'Q4 风险审核'),
    'q5': ('q5_backtest_gate_v2.py', 'Q5 回测验证'),
}


def detect_report_type(filepath: str) -> str:
    """根据文件名自动识别报告类型"""
    name = Path(filepath).name.lower()
    if any(k in name for k in ['板块', 'sector', '评分']):
        return 'q2'
    if any(k in name for k in ['个股', 'stock', '筛选', 'picker']):
        return 'q3'
    if any(k in name for k in ['风险', 'review', '审核']):
        return 'q4'
    if any(k in name for k in ['回测', 'backtest', '验证']):
        return 'q5'
    if any(k in name for k in ['宏观', 'macro', '指数', '方向']):
        return 'q1'
    return None


def run_gate(filepath: str, gate_script: str, gate_name: str) -> bool:
    """运行单个门控脚本"""
    gate_path = GATE_DIR / gate_script
    if not gate_path.exists():
        print(f"[ERROR] 门控脚本不存在: {gate_path}")
        return False

    print(f"\n{'='*60}")
    print(f"运行 {gate_name} 门控")
    print(f"{'='*60}")

    result = subprocess.run(
        [sys.executable, str(gate_path), filepath],
        capture_output=False,
        text=True,
    )
    return result.returncode == 0


def main():
    if len(sys.argv) < 2:
        print("用法: python tools/run_quality_gates.py <报告文件路径>")
        print("\n示例:")
        print("  python tools/run_quality_gates.py 报告/2026-05-22/板块分析_20260522_五维评分.md")
        print("  python tools/run_quality_gates.py 报告/2026-05-22/个股深度筛选与推荐_2026-05-22.md")
        sys.exit(1)

    filepath = sys.argv[1]
    report_type = detect_report_type(filepath)

    if not report_type:
        print(f"[ERROR] 无法识别报告类型: {Path(filepath).name}")
        print("支持的类型: Q1宏观 / Q2板块 / Q3个股 / Q4审核 / Q5回测")
        sys.exit(1)

    gate_script, gate_name = GATE_MAP[report_type]
    passed = run_gate(filepath, gate_script, gate_name)

    print(f"\n{'='*60}")
    if passed:
        print(f"[PASS] {gate_name} 门控通过 [OK]")
    else:
        print(f"[FAIL] {gate_name} 门控未通过 [FAIL]")
        print("请根据失败原因重写报告后重新运行。")
    print(f"{'='*60}")

    sys.exit(0 if passed else 1)


if __name__ == '__main__':
    main()
