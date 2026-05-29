"""TDD 测试：FastAPI HTTP API"""
import asyncio
from httpx import AsyncClient, ASGITransport
from stockai_v5.tests.test_framework import TestSuite
from stockai_v5.api.main import app, job_store, checkpoint_mgr
from stockai_v5.orchestrator.state import PipelineState, StageStatus


class TestAPI(TestSuite):
    """FastAPI 集成测试"""

    def setup(self):
        """清理测试数据"""
        job_store.clear()
        # 清理 checkpoint
        for pid in list(checkpoint_mgr.list_all().keys()):
            checkpoint_mgr.delete(pid)

    def test_health_check(self):
        """健康检查端点"""
        async def run():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/health")
                assert response.status_code == 200
                data = response.json()
                assert data["status"] == "ok"
                assert data["version"] == "5.1.0"

        asyncio.get_event_loop().run_until_complete(run())

    def test_create_pipeline(self):
        """创建流水线"""
        async def run():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post("/api/v1/pipeline", json={"date": "2026-05-29"})
                assert response.status_code == 200
                data = response.json()
                assert "pipeline_id" in data
                assert data["status"] == "queued"
                assert data["current_stage"] == "S1"

                # 验证进入 job_store
                assert data["pipeline_id"] in job_store

        asyncio.get_event_loop().run_until_complete(run())

    def test_get_pipeline(self):
        """查询流水线状态"""
        async def run():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 先创建
                create_resp = await client.post("/api/v1/pipeline", json={"date": "2026-05-29"})
                pid = create_resp.json()["pipeline_id"]

                # 查询
                get_resp = await client.get(f"/api/v1/pipeline/{pid}")
                assert get_resp.status_code == 200
                data = get_resp.json()
                assert data["pipeline_id"] == pid

        asyncio.get_event_loop().run_until_complete(run())

    def test_get_pipeline_not_found(self):
        """查询不存在的流水线 → 404"""
        async def run():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/pipeline/non-existent")
                assert response.status_code == 404

        asyncio.get_event_loop().run_until_complete(run())

    def test_get_pipeline_state(self):
        """获取完整 checkpoint"""
        async def run():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 创建并手动保存 checkpoint
                state = PipelineState(pipeline_id="test-checkpoint-123", date="2026-05-29")
                state.products["S1"] = {"direction": "bull"}
                checkpoint_mgr.save(state)
                job_store["test-checkpoint-123"] = {"status": "running"}

                response = await client.get("/api/v1/pipeline/test-checkpoint-123/state")
                assert response.status_code == 200
                data = response.json()
                assert data["pipeline_id"] == "test-checkpoint-123"
                assert data["products"]["S1"]["direction"] == "bull"

        asyncio.get_event_loop().run_until_complete(run())

    def test_submit_intervention_continue(self):
        """人工介入 continue"""
        async def run():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 创建 WAITING_INTERVENTION 状态
                state = PipelineState(pipeline_id="test-intervention", date="2026-05-29")
                state.status = StageStatus.WAITING_INTERVENTION
                state.current_stage = "interrupt"
                state.execution_log.append({"stage": "S2", "action": "audit_fail"})
                checkpoint_mgr.save(state)
                job_store["test-intervention"] = {"status": "waiting_intervention"}

                response = await client.post(
                    "/api/v1/pipeline/test-intervention/intervention",
                    json={"decision": "continue"}
                )
                assert response.status_code == 200
                data = response.json()
                assert data["decision"] == "continue"
                assert data["status"] == "running"

        asyncio.get_event_loop().run_until_complete(run())

    def test_submit_intervention_abort(self):
        """人工介入 abort"""
        async def run():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                state = PipelineState(pipeline_id="test-abort", date="2026-05-29")
                state.status = StageStatus.WAITING_INTERVENTION
                state.current_stage = "interrupt"
                checkpoint_mgr.save(state)
                job_store["test-abort"] = {"status": "waiting_intervention"}

                response = await client.post(
                    "/api/v1/pipeline/test-abort/intervention",
                    json={"decision": "abort"}
                )
                assert response.status_code == 200
                data = response.json()
                assert data["status"] == "aborted"

        asyncio.get_event_loop().run_until_complete(run())

    def test_intervention_not_waiting(self):
        """非 WAITING_INTERVENTION 状态提交 → 400"""
        async def run():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                state = PipelineState(pipeline_id="test-not-waiting", date="2026-05-29")
                state.status = StageStatus.RUNNING
                checkpoint_mgr.save(state)
                job_store["test-not-waiting"] = {"status": "running"}

                response = await client.post(
                    "/api/v1/pipeline/test-not-waiting/intervention",
                    json={"decision": "continue"}
                )
                assert response.status_code == 400

        asyncio.get_event_loop().run_until_complete(run())
