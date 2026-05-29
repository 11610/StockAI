"""自建 Checkpoint 管理器 —— v5.1 替代 LangGraph checkpointer

JSON 明文格式，人类可读、可手动编辑、可调试。
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Optional

from stockai_v5_kimi.config import get_config
from stockai_v5_kimi.exceptions import CheckpointError


class CheckpointManager:
    """
    v5.1 自建断点管理器。
    替代 LangGraph checkpointer，完全透明可控。
    """

    def __init__(self, checkpoint_dir: str | None = None):
        self.checkpoint_dir = Path(checkpoint_dir or get_config().checkpoint_dir)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)

    def save(self, state) -> str:
        """保存状态到 JSON 文件"""
        from stockai_v5_kimi.orchestrator.state import PipelineState
        if not isinstance(state, PipelineState):
            raise CheckpointError(f"不支持的状态类型: {type(state)}")

        checkpoint_path = self.checkpoint_dir / f"{state.pipeline_id}.json"
        try:
            with open(checkpoint_path, 'w', encoding='utf-8') as f:
                json.dump(state.to_dict(), f, ensure_ascii=False, indent=2)
            return str(checkpoint_path)
        except (OSError, TypeError) as e:
            raise CheckpointError(f"保存 checkpoint 失败: {e}") from e

    def load(self, pipeline_id: str) -> Optional["PipelineState"]:
        """从 JSON 文件恢复状态"""
        from stockai_v5_kimi.orchestrator.state import PipelineState
        checkpoint_path = self.checkpoint_dir / f"{pipeline_id}.json"
        if not checkpoint_path.exists():
            return None
        try:
            with open(checkpoint_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return PipelineState.from_dict(data)
        except (OSError, json.JSONDecodeError, KeyError) as e:
            raise CheckpointError(f"加载 checkpoint 失败: {e}") from e

    def list_checkpoints(self) -> list[str]:
        """列出所有可恢复的流水线"""
        return [f.stem for f in self.checkpoint_dir.glob("*.json")]

    def delete(self, pipeline_id: str):
        """删除 checkpoint"""
        checkpoint_path = self.checkpoint_dir / f"{pipeline_id}.json"
        if checkpoint_path.exists():
            checkpoint_path.unlink()
