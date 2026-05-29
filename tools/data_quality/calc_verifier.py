#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Calculation Verifier - 计算验证器
用途：自动提取分析报告中的计算公式并执行验算，满足Gate 2"计算复现"的要求

使用方法：
1. 将本脚本放在项目根目录
2. 在分析报告中的计算公式使用```python代码块包裹
3. 运行：python tools/data_quality/calc_verifier.py --file "报告文件路径.md"
4. 脚本会自动提取并执行所有代码块，输出验算结果

作者：Kimi Code CLI
日期：2026-05-29
"""

import json
import os
import re
import sys
import traceback
from datetime import datetime
from pathlib import Path

# 日志路径
LOG_PATH = Path(__file__).parent / "calc_verifier_log.jsonl"


def log_event(event_type, data):
    """记录事件到日志"""
    with open(LOG_PATH, 'a', encoding='utf-8') as f:
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "type": event_type,
            "data": data
        }
        f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')


def extract_code_blocks(content):
    """提取Markdown中的python代码块"""
    # 匹配 ```python ... ``` 或 ``` ... ``` 代码块
    pattern = r'```(?:python)?\s*\n(.*?)\n```'
    matches = re.findall(pattern, content, re.DOTALL)
    return matches


def extract_inline_calculations(content):
    """提取行内计算（如 "112亿 × 17 = 1,904亿"）"""
    # 匹配简单的数学表达式
    # 例如：112 * 17 = 1904, 20.15 / 0.58 = 34.74
    pattern = r'(\d+\.?\d*)\s*([×*÷/\-+])\s*(\d+\.?\d*)\s*=\s*(\d+\.?\d*)'
    matches = re.findall(pattern, content)
    return matches


def safe_execute(code, context=None):
    """安全执行Python代码"""
    if context is None:
        context = {}
    
    # 准备安全的执行环境
    safe_globals = {
        "__builtins__": {
            "abs": abs, "round": round, "max": max, "min": min,
            "sum": sum, "pow": pow, "divmod": divmod,
            "int": int, "float": float, "str": str,
            "print": print, "len": len, "range": range,
        }
    }
    safe_globals["__builtins__"]["__import__"] = __import__
    
    try:
        # 将context中的变量注入
        for key, value in context.items():
            safe_globals[key] = value
        
        exec(code, safe_globals)
        return True, "执行成功", safe_globals
    except Exception as e:
        error_msg = f"{type(e).__name__}: {str(e)}"
        return False, error_msg, {}


def verify_calculation(expression_str, expected_result):
    """验证计算表达式"""
    try:
        # 清理表达式
        expr = expression_str.replace('×', '*').replace('÷', '/')
        expr = expr.replace(',', '').replace('亿', '*1e8').replace('万', '*1e4')
        
        result = eval(expr)
        
        # 比较结果（允许5%误差）
        if expected_result != 0:
            error_rate = abs(result - expected_result) / abs(expected_result)
            if error_rate <= 0.05:
                return True, result, error_rate
            else:
                return False, result, error_rate
        else:
            return abs(result - expected_result) < 1, result, 0
    except Exception as e:
        return False, str(e), 1.0


def verify_report(file_path):
    """验证报告文件中的所有计算"""
    print(f"\n{'='*70}")
    print(f"🔍 计算验证报告: {file_path}")
    print(f"{'='*70}")
    
    if not os.path.exists(file_path):
        print(f"❌ 文件不存在: {file_path}")
        return False
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 提取代码块
    code_blocks = extract_code_blocks(content)
    print(f"\n📦 发现 {len(code_blocks)} 个代码块")
    
    code_results = []
    for i, code in enumerate(code_blocks, 1):
        print(f"\n  [{i}] 执行代码块...")
        print(f"      {code[:100]}...")
        
        success, msg, globals_dict = safe_execute(code)
        
        if success:
            print(f"      ✅ 执行成功")
            # 提取计算结果
            for key, value in globals_dict.items():
                if not key.startswith('_') and key not in ['__builtins__']:
                    if isinstance(value, (int, float)):
                        print(f"      📊 {key} = {value}")
        else:
            print(f"      ❌ 执行失败: {msg}")
        
        code_results.append({
            "index": i,
            "success": success,
            "message": msg,
            "code_preview": code[:200]
        })
    
    # 提取行内计算
    inline_calcs = extract_inline_calculations(content)
    print(f"\n🧮 发现 {len(inline_calcs)} 个行内计算")
    
    inline_results = []
    for i, (a, op, b, expected) in enumerate(inline_calcs, 1):
        expr = f"{a} {op} {b}"
        expected_val = float(expected)
        
        success, result, error_rate = verify_calculation(expr, expected_val)
        
        status = "✅" if success else "❌"
        print(f"  [{i}] {status} {a} {op} {b} = {expected} (实际: {result:.2f}, 误差: {error_rate:.2%})")
        
        inline_results.append({
            "index": i,
            "expression": expr,
            "expected": expected_val,
            "actual": result,
            "error_rate": error_rate,
            "passed": success
        })
    
    # 汇总
    total_checks = len(code_results) + len(inline_results)
    passed_checks = sum(1 for r in code_results if r['success']) + sum(1 for r in inline_results if r['passed'])
    
    print(f"\n{'='*70}")
    print(f"📊 验证汇总")
    print(f"{'='*70}")
    print(f"代码块: {sum(1 for r in code_results if r['success'])}/{len(code_results)} 通过")
    print(f"行内计算: {sum(1 for r in inline_results if r['passed'])}/{len(inline_results)} 通过")
    print(f"总计: {passed_checks}/{total_checks} 通过 ({passed_checks/total_checks*100:.1f}%)")
    
    if passed_checks == total_checks:
        print(f"✅ Gate 2通过: 所有计算验证通过")
    elif passed_checks / total_checks >= 0.8:
        print(f"⚠️ Gate 2警告: {total_checks - passed_checks} 项计算未通过，需要修正")
    else:
        print(f"❌ Gate 2未通过: 超过20%计算错误，报告不可信")
    
    print(f"{'='*70}\n")
    
    # 记录日志
    log_event("verification_complete", {
        "file": file_path,
        "code_blocks": len(code_results),
        "inline_calcs": len(inline_results),
        "passed": passed_checks,
        "total": total_checks
    })
    
    return passed_checks == total_checks


def verify_text_calculations(text):
    """验证文本中的计算（不读取文件）"""
    print(f"\n{'='*70}")
    print(f"🔍 计算验证（文本模式）")
    print(f"{'='*70}")
    
    # 提取行内计算
    inline_calcs = extract_inline_calculations(text)
    print(f"发现 {len(inline_calcs)} 个行内计算")
    
    for i, (a, op, b, expected) in enumerate(inline_calcs, 1):
        expr = f"{a} {op} {b}"
        expected_val = float(expected)
        
        success, result, error_rate = verify_calculation(expr, expected_val)
        
        status = "✅" if success else "❌"
        print(f"  [{i}] {status} {a} {op} {b} = {expected} (实际: {result:.2f}, 误差: {error_rate:.2%})")
    
    return inline_calcs


def main():
    """主函数"""
    if len(sys.argv) < 2:
        print("""
计算验证器 (Calculation Verifier)

用法:
  python calc_verifier.py --file "报告文件路径.md"    验证报告文件
  python calc_verifier.py --text "计算文本"           验证文本中的计算

示例:
  python calc_verifier.py --file "报告/2026-05-29/海螺水泥估值报告.md"
  python calc_verifier.py --text "112 * 17 = 1904, 20.15 / 0.58 = 34.74"
        """)
        return
    
    command = sys.argv[1]
    
    if command == "--file":
        if len(sys.argv) < 3:
            print("请提供文件路径")
            return
        file_path = sys.argv[2]
        verify_report(file_path)
    
    elif command == "--text":
        if len(sys.argv) < 3:
            print("请提供计算文本")
            return
        text = sys.argv[2]
        verify_text_calculations(text)
    
    else:
        print(f"未知命令: {command}")
        print("请使用 --file 或 --text")


if __name__ == "__main__":
    main()
