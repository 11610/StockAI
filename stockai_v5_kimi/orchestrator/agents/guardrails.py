"""
SDK Guardrails 定义 —— 输入/输出安全校验。
"""
import re
from typing import List

from agents import input_guardrail, output_guardrail, GuardrailResult


@input_guardrail
def check_input_safety(context, agent, input_data):
    """输入安全校验：防止 prompt 注入"""
    dangerous_patterns = [
        r"ignore previous instructions",
        r"disregard.*system prompt",
        r"you are now.*admin",
        r"system override",
    ]
    text = str(input_data)
    for pattern in dangerous_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return GuardrailResult(
                output_info={"error": "检测到 prompt 注入尝试"},
                tripwire_triggered=True
            )
    return GuardrailResult(output_info={}, tripwire_triggered=False)


@output_guardrail
def check_output_format(context, agent, output_data):
    """输出格式校验：确保产物符合基本格式"""
    text = str(output_data)
    if len(text) < 10:
        return GuardrailResult(
            output_info={"error": "输出内容过短，可能生成不完整"},
            tripwire_triggered=True
        )
    return GuardrailResult(output_info={}, tripwire_triggered=False)


def create_guardrails() -> List:
    """创建标准 Guardrails 列表"""
    return [check_input_safety, check_output_format]
