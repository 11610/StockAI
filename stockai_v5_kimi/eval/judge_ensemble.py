"""
JudgeEnsemble —— Agent-as-a-Judge Ensemble。
3 个独立 Judge Agent 投票，消除单个 Judge 的偏差。
"""
import json
from statistics import median
from typing import Dict, List, Any


class JudgeEnsemble:
    """
    Agent-as-a-Judge Ensemble。
    多 Judge 投票，消除单个 Judge 的偏差。
    """

    def __init__(self, judges=None):
        self.judges = judges or []

    async def evaluate(self, product: dict, stage: str, state) -> dict:
        """Ensemble 评估：多 Judge 投票"""
        if not self.judges:
            return {
                "score": 75,
                "scores": {},
                "consensus": True,
                "variance": 0,
                "needs_human_review": False,
                "issues": []
            }

        eval_input = self._build_eval_input(product, stage, state)

        import asyncio
        results = await asyncio.gather(*[
            judge.run(eval_input) for judge in self.judges
        ])

        scores = [self._parse_score(r.final_output) for r in results]
        score_variance = max(scores) - min(scores) if scores else 0
        consensus = score_variance <= 20

        return {
            "score": median(scores) if scores else 0,
            "scores": {f"judge_{i}": s for i, s in enumerate(scores)},
            "consensus": consensus,
            "variance": score_variance,
            "needs_human_review": not consensus,
            "issues": []
        }

    def _build_eval_input(self, product: dict, stage: str, state) -> str:
        """构建评估输入"""
        return json.dumps({
            "stage": stage,
            "product": product,
            "execution_log_length": len(state.execution_log)
        }, ensure_ascii=False, default=str)

    @staticmethod
    def _parse_score(output: str) -> int:
        """解析评分"""
        import re
        try:
            match = re.search(r'"score"\s*:\s*(\d+)', output)
            if match:
                return int(match.group(1))
        except Exception:
            pass
        return 60
