"""Checkpoint 管理器 —— JSON 白盒持久化

v5.1 核心设计：替代 LangGraph checkpointer 黑盒，使用人类可读的 JSON。
"""
from __future__ import annotations
import json
import os
import tempfile
from typing import Optional, Dict, Any
from pathlib import Path
from datetime import datetime

from stockai_v5.orchestrator.state import PipelineState
from stockai_v5.config import get_config
from stockai_v5.exceptions import CheckpointError


class _PipelineJSONEncoder(json.JSONEncoder):
    """处理 PipelineState 中可能出现的不可序列化类型"""

    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, set):
            return list(obj)
        return super().default(obj)


class CheckpointManager:
    """
    自建 CheckpointManager。
    - 存储格式：JSON 明文（人类可读、可手动编辑）
    - 存储位置：data/checkpoint/{pipeline_id}.json
    - 自动清理：可配置保留数量上限
    """

    def __init__(self, base_dir: str | None = None):
        cfg = get_config().checkpoint
        self.base_dir = Path(base_dir or cfg.base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._max_keep = cfg.max_keep
        self._auto_cleanup = cfg.auto_cleanup

    def save(self, state: PipelineState) -> str:
        """保存状态到 JSON 文件，返回文件路径（原子写入）"""
        filepath = self.base_dir / f"{state.pipeline_id}.json"
        tmp_path = filepath.with_suffix(".tmp")
        data = state.to_dict()
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2, cls=_PipelineJSONEncoder)
            # 原子替换，避免并发写入导致文件损坏
            os.replace(tmp_path, filepath)
        except (TypeError, OSError) as e:
            # 清理临时文件
            if tmp_path.exists():
                tmp_path.unlink()
            raise CheckpointError(f"Checkpoint 保存失败: {e}") from e

        if self._auto_cleanup:
            self._cleanup_old_checkpoints()
        return str(filepath)

    def _cleanup_old_checkpoints(self):
        """清理超出保留上限的旧 checkpoint"""
        if self._max_keep <= 0:
            return
        files = sorted(self.base_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old_file in files[self._max_keep:]:
            old_file.unlink(missing_ok=True)

    def load(self, pipeline_id: str) -> Optional[PipelineState]:
        """从 JSON 文件加载状态"""
        filepath = self.base_dir / f"{pipeline_id}.json"
        if not filepath.exists():
            return None
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        return PipelineState.from_dict(data)

    def list_all(self) -> Dict[str, str]:
        """列出所有 checkpoint 文件"""
        result = {}
        for f in self.base_dir.glob("*.json"):
            result[f.stem] = str(f)
        return result

    def delete(self, pipeline_id: str) -> bool:
        """删除 checkpoint 文件"""
        filepath = self.base_dir / f"{pipeline_id}.json"
        if filepath.exists():
            filepath.unlink()
            return True
        return False
