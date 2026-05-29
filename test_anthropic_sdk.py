"""测试 anthropic SDK 与 Kimi API 的完整兼容性（系统提示 + JSON）"""
import asyncio
import os
import json
from dotenv import load_dotenv

load_dotenv("stockai_v5/.env")

from anthropic import AsyncAnthropic

API_KEY = os.environ.get("KIMI_API_KEY")
# Anthropic 协议端点（与 OpenAI /v1 不同）
BASE_URL = "https://api.kimi.com/coding/"
MODEL = os.environ.get("KIMI_MODEL", "kimi-for-coding")

print(f"BASE_URL: {BASE_URL}")
print(f"MODEL: {MODEL}")
print(f"API_KEY exists: {bool(API_KEY)}")


async def test_basic():
    """基础连接测试"""
    print("\n=== 测试 1: 基础连接 ===")
    client = AsyncAnthropic(api_key=API_KEY, base_url=BASE_URL)
    try:
        response = await client.messages.create(
            model=MODEL,
            max_tokens=100,
            messages=[{"role": "user", "content": "Say hi"}],
        )
        print(f"成功: {response.content[0].text[:100]}")
        return True
    except Exception as e:
        print(f"失败: {e}")
        return False


async def test_system_prompt():
    """系统提示测试"""
    print("\n=== 测试 2: 系统提示 ===")
    client = AsyncAnthropic(api_key=API_KEY, base_url=BASE_URL)
    try:
        response = await client.messages.create(
            model=MODEL,
            max_tokens=200,
            system="你是一个宏观分析专家。只回答宏观经济问题。",
            messages=[{"role": "user", "content": "分析当前市场环境"}],
        )
        print(f"成功: {response.content[0].text[:200]}")
        return True
    except Exception as e:
        print(f"失败: {e}")
        return False


async def test_json_output():
    """JSON 输出测试（项目核心需求）"""
    print("\n=== 测试 3: JSON 输出 ===")
    client = AsyncAnthropic(api_key=API_KEY, base_url=BASE_URL)
    try:
        response = await client.messages.create(
            model=MODEL,
            max_tokens=500,
            system="""你是宏观分析专家。输出严格的 JSON 格式，包含：
- direction: "bull" 或 "bear" 或 "neutral"
- position_coeff: 0.0~1.0 的浮点数
- macro_score: 0~100 的整数
- reasoning: 分析理由（50字以内）

只输出 JSON，不要 markdown 代码块。""",
            messages=[{"role": "user", "content": "请基于日期 2026-05-29 进行宏观分析"}],
        )
        text = response.content[0].text.strip()
        print(f"原始输出: {text[:300]}")

        # 尝试解析 JSON
        try:
            data = json.loads(text)
            print(f"JSON 解析成功: {data}")
            assert "direction" in data
            assert "position_coeff" in data
            print("字段验证通过！")
            return True
        except json.JSONDecodeError as e:
            print(f"JSON 解析失败: {e}")
            return False
    except Exception as e:
        print(f"失败: {e}")
        return False


async def main():
    results = []
    results.append(("基础连接", await test_basic()))
    results.append(("系统提示", await test_system_prompt()))
    results.append(("JSON 输出", await test_json_output()))

    print("\n=== 测试结果汇总 ===")
    for name, ok in results:
        print(f"  {name}: {'通过' if ok else '失败'}")

    all_pass = all(r[1] for r in results)
    if all_pass:
        print("\n所有测试通过！anthropic SDK 可以替代 httpx 直接调用。")
    else:
        print("\n部分测试失败，需要进一步排查。")


if __name__ == "__main__":
    asyncio.run(main())
