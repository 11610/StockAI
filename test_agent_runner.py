"""TDD 测试：Agent + Runner + KimiModel 端到端"""
import asyncio
import os
from dotenv import load_dotenv

load_dotenv("stockai_v5/.env")

from agents import Agent, Runner, set_tracing_disabled
from pydantic import BaseModel

# 复用 test_kimi_model.py 中的 KimiModel
from test_kimi_model import KimiModel


class MacroOutput(BaseModel):
    direction: str
    position_coeff: float
    macro_score: int
    reasoning: str


async def test_runner_with_kimi_model():
    """测试：Runner.run 使用 KimiModel 能正确执行"""
    print("=== 测试：Runner + Agent + KimiModel 端到端 ===")

    set_tracing_disabled(True)

    model = KimiModel()
    agent = Agent(
        name="宏观分析师",
        instructions="你是宏观分析专家。分析当前宏观环境。输出 JSON 包含 direction, position_coeff, macro_score, reasoning。",
        model=model,
        output_type=MacroOutput,
    )

    try:
        result = await Runner.run(agent, "请基于日期 2026-05-29 进行宏观分析")
        print(f"Runner 完成！final_output 类型: {type(result.final_output)}")
        print(f"final_output: {result.final_output}")

        # 验证输出
        output = result.final_output
        assert hasattr(output, "direction"), "输出缺少 direction"
        assert hasattr(output, "position_coeff"), "输出缺少 position_coeff"
        print("\n通过！Agent + Runner + KimiModel 端到端工作正常")
        return True
    except Exception as e:
        print(f"失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_agent_with_output_type():
    """测试：Agent 的 output_type（Pydantic 模型）能被正确解析"""
    print("\n=== 测试：output_type 解析 ===")

    set_tracing_disabled(True)

    model = KimiModel()
    agent = Agent(
        name="宏观分析师",
        instructions="""你是宏观分析专家。输出严格的 JSON：
{"direction": "bull"|"bear"|"neutral", "position_coeff": 0.0~1.0, "macro_score": 0~100, "reasoning": "分析理由"}""",
        model=model,
        output_type=MacroOutput,
    )

    try:
        result = await Runner.run(agent, "2026-05-29 宏观分析")
        output = result.final_output
        assert output.direction in ("bull", "bear", "neutral")
        assert 0 <= output.position_coeff <= 1
        assert 0 <= output.macro_score <= 100
        print(f"通过！direction={output.direction}, position_coeff={output.position_coeff}, macro_score={output.macro_score}")
        return True
    except Exception as e:
        print(f"失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    r1 = await test_runner_with_kimi_model()
    r2 = await test_agent_with_output_type()

    if r1 and r2:
        print("\n=== 所有端到端测试通过！KimiModel 可投入生产 ===")
    else:
        print("\n=== 部分测试失败 ===")


if __name__ == "__main__":
    asyncio.run(main())
