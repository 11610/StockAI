"""
StockAI v5 - Checkpoint 管理器
基于架构方案 v5.1 设计，JSON 白盒持久化（替代 LangGraph checkpointer 黑盒）
"""

import json
from pathlib import Path
from typing import Optional, List

from orchestrator.state import PipelineState


class CheckpointManager:
    """
    自建断点管理器。
    替代 LangGraph checkpointer，完全透明可控。
    """

    def __init__(self, checkpoint_dir: str = "data/checkpoint"):
        self.checkpoint_dir = Path(checkpoint_dir)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)

    def save(self, state: PipelineState) -> str:
        """保存状态到 JSON 文件"""
        pipeline_id = state["pipeline_id"]
        checkpoint_path = self.checkpoint_dir / f"{pipeline_id}.json"

        with open(checkpoint_path, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2, default=str)

        return str(checkpoint_path)

    def load(self, pipeline_id: str) -> Optional[PipelineState]:
        """从 JSON 文件恢复状态"""
        checkpoint_path = self.checkpoint_dir / f"{pipeline_id}.json"
        if not checkpoint_path.exists():
            return None

        with open(checkpoint_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # 确保是 PipelineState 格式
        return data

    def list_checkpoints(self) -> List[str]:
        """列出所有可恢复的流水线"""
        return [f.stem for f in self.checkpoint_dir.glob("*.json")]

    def delete(self, pipeline_id: str):
        """删除 checkpoint"""
        checkpoint_path = self.checkpoint_dir / f"{pipeline_id}.json"
        if checkpoint_path.exists():
            checkpoint_path.unlink()

    def exists(self, pipeline_id: str) -> bool:
        """检查 checkpoint 是否存在"""
        return (self.checkpoint_dir / f"{pipeline_id}.json").exists()
