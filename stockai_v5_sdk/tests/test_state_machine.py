"""
状态机单元测试。
"""
import pytest
import asyncio

from stockai_v5_sdk.agent_runtime.schemas import PipelineState, StageStatus, StagePhase
from stockai_v5_sdk.agent_runtime.checkpoint import CheckpointManager
from stockai_v5_sdk.validation.engine import ValidationEngine
from stockai_v5_sdk.orchestrator.state_machine import StateMachine
from stockai_v5_sdk.orchestrator.handlers.stage_runner import StageRunner


@pytest.fixture
def checkpoint_mgr(tmp_path):
    return CheckpointManager(checkpoint_dir=str(tmp_path / "checkpoint"))


@pytest.fixture
def validation_engine():
    return ValidationEngine()


@pytest.fixture
def base_state():
    return PipelineState(
        pipeline_id="test-001",
        date="2026-05-29"
    )


def test_state_serialization(base_state):
    """测试状态序列化/反序列化"""
    data = base_state.to_dict()
    restored = PipelineState.from_dict(data)
    assert restored.pipeline_id == base_state.pipeline_id
    assert restored.date == base_state.date


def test_checkpoint_save_load(base_state, checkpoint_mgr):
    """测试 Checkpoint 保存和加载"""
    path = checkpoint_mgr.save(base_state)
    loaded = checkpoint_mgr.load(base_state.pipeline_id)
    assert loaded is not None
    assert loaded.pipeline_id == base_state.pipeline_id


@pytest.mark.asyncio
async def test_state_machine_init(base_state, checkpoint_mgr, validation_engine):
    """测试状态机初始化"""
    sm = StateMachine(
        state=base_state,
        checkpoint_mgr=checkpoint_mgr,
        validation_engine=validation_engine,
        agents={},
    )
    assert sm.state.current_stage == "init"


@pytest.mark.asyncio
async def test_stage_order():
    """测试 Stage 顺序"""
    from stockai_v5_sdk.orchestrator.state_machine import STAGE_ORDER
    assert STAGE_ORDER == ["S1", "S2", "S3", "S4", "S6", "S7", "S5", "S8"]
