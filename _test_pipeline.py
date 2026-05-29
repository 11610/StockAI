import asyncio
import os
from dotenv import load_dotenv

load_dotenv("stockai_v5/.env")

from stockai_v5.agent_runtime.stockai_agents import run_stockai_pipeline

async def main():
    print("=== 测试 StockAI 流水线（S1-S2 简化版）===")
    print(f"KIMI_API_KEY exists: {bool(os.environ.get('KIMI_API_KEY'))}")
    print(f"KIMI_MODEL: {os.environ.get('KIMI_MODEL', 'not set')}")

    try:
        # 只运行完整流水线
        result = await run_stockai_pipeline("2026-05-29")
        print("\n=== 流水线完成 ===")
        for stage, data in result.items():
            print(f"[{stage}] {data}")
    except Exception as e:
        print(f"流水线失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
