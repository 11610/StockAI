"""TDD 测试：PipelineState 核心状态"""
from stockai_v5.tests.test_framework import TestSuite
from stockai_v5.orchestrator.state import (
    PipelineState, StagePhase, StageStatus, ValidationStatus,
    STAGES_WITH_AUDIT, STAGES_VALIDATE_ONLY, STAGE_ORDER
)


class TestPipelineState(TestSuite):
    """PipelineState 单元测试"""

    def test_default_initialization(self):
        """默认初始化：当前 stage=S1，phase=EXECUTE，status=RUNNING"""
        state = PipelineState()
        assert state.current_stage == "S1"
        assert state.current_phase == StagePhase.EXECUTE
        assert state.status == StageStatus.RUNNING
        assert state.pipeline_id is not None
        assert len(state.execution_log) == 0

    def test_phase_enum_values(self):
        """StagePhase 枚举值正确"""
        assert StagePhase.EXECUTE.value == "execute"
        assert StagePhase.VALIDATE.value == "validate"
        assert StagePhase.AUDIT.value == "audit"
        assert StagePhase.TOTAL_AUDIT.value == "total_audit"

    def test_stage_classification(self):
        """Stage 分类常量正确"""
        assert STAGES_WITH_AUDIT == {"S1", "S2", "S3", "S7"}
        assert STAGES_VALIDATE_ONLY == {"S4", "S6", "S8"}
        assert STAGE_ORDER == ["S1", "S2", "S3", "S4", "S6", "S7", "S5", "S8"]

    def test_serialization_roundtrip(self):
        """序列化/反序列化往返正确"""
        state = PipelineState(
            date="2026-05-29",
            current_stage="S3",
            current_phase=StagePhase.AUDIT,
            products={"S1": {"direction": "bull"}},
            audit_feedback={"S1": "缺少PPI数据"},
            retry_counts={"S1_audit": 1}
        )
        state.log_action("S1", "execute", {"tokens": 100})

        d = state.to_dict()
        restored = PipelineState.from_dict(d)

        assert restored.date == "2026-05-29"
        assert restored.current_stage == "S3"
        assert restored.current_phase == StagePhase.AUDIT
        assert restored.products["S1"]["direction"] == "bull"
        assert restored.audit_feedback["S1"] == "缺少PPI数据"
        assert restored.retry_counts["S1_audit"] == 1
        assert len(restored.execution_log) == 1

    def test_json_persistence(self):
        """JSON 持久化往返正确（白盒 checkpoint 设计）"""
        import json
        state = PipelineState(date="2026-05-29")
        state.products["S1"] = {"position_coeff": 0.8}

        json_str = json.dumps(state.to_dict(), ensure_ascii=False, indent=2)
        loaded = json.loads(json_str)
        restored = PipelineState.from_dict(loaded)

        assert restored.date == "2026-05-29"
        assert restored.products["S1"]["position_coeff"] == 0.8

    def test_retry_count(self):
        """重试计数器正确工作"""
        state = PipelineState()
        assert state.get_retry_count("S1", StagePhase.VALIDATE) == 0

        state.increment_retry("S1", StagePhase.VALIDATE)
        state.increment_retry("S1", StagePhase.VALIDATE)
        assert state.get_retry_count("S1", StagePhase.VALIDATE) == 2

        state.increment_retry("S1", StagePhase.AUDIT)
        assert state.get_retry_count("S1", StagePhase.AUDIT) == 1

    def test_reset_retries(self):
        """重置重试计数正确"""
        state = PipelineState()
        state.increment_retry("S1", StagePhase.VALIDATE)
        state.increment_retry("S1", StagePhase.AUDIT)
        state.increment_retry("S2", StagePhase.VALIDATE)

        state.reset_retries_for_stage("S1")
        assert state.get_retry_count("S1", StagePhase.VALIDATE) == 0
        assert state.get_retry_count("S1", StagePhase.AUDIT) == 0
        assert state.get_retry_count("S2", StagePhase.VALIDATE) == 1

    def test_log_action(self):
        """执行日志记录正确"""
        state = PipelineState()
        state.current_phase = StagePhase.VALIDATE
        state.log_action("S1", "validate", {"status": "pass"})

        assert len(state.execution_log) == 1
        assert state.execution_log[0]["stage"] == "S1"
        assert state.execution_log[0]["action"] == "validate"
        assert state.execution_log[0]["status"] == "pass"
        assert "timestamp" in state.execution_log[0]

    def test_forward_compatibility(self):
        """未知字段过滤（向前兼容）"""
        data = {
            "pipeline_id": "test-123",
            "date": "2026-05-29",
            "current_stage": "S2",
            "current_phase": "execute",
            "unknown_future_field": "should_be_ignored",
            "another_new_field": 42
        }
        state = PipelineState.from_dict(data)
        assert state.current_stage == "S2"
        assert state.date == "2026-05-29"
