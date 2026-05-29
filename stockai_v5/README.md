# StockAI v5.1 — Agent 驱动的股票分析流水线

手写状态机 + OpenAI Agent SDK（预留接口）+ 外部校验引擎。每个分析 Stage 有独立的 EXECUTE → VALIDATE → AUDIT 内循环，S5 TotalAuditor 在 S7 之后审核全阶段一致性。

---

## 目录

- [架构概述](#架构概述)
- [安装](#安装)
- [CLI 使用](#cli-使用)
- [API 服务](#api-服务)
- [配置系统](#配置系统)
- [超时机制](#超时机制)
- [运行测试](#运行测试)
- [目录结构](#目录结构)

---

## 架构概述

```
S1(宏观分析) → S2(板块选择) → S3(个股筛选) → S4(计算验算)
                                              ↓
S8(报告整合) ← S5(总审核) ← S7(回测验证) ← S6(Fresh Context审计)
```

- **S1/S2/S3/S7**：完整内循环 `EXECUTE → VALIDATE → AUDIT`，失败时自动重试并注入审核反馈
- **S4/S6/S8**：仅 `EXECUTE → VALIDATE`
- **S5**：在 S7 之后执行 `TOTAL_AUDIT`，审核 S1+S2+S3+S7 四阶段一致性
- **人工介入**：任一 Stage 重试 3 次仍失败时进入 `WAITING_INTERVENTION`，可通过 API 提交 continue/abort

核心模块：

| 模块 | 职责 |
|------|------|
| `orchestrator/state_machine.py` | 手写状态机，显式控制流 |
| `orchestrator/state.py` | PipelineState 全局状态定义 |
| `validation/engine.py` | 外部校验引擎（Schema + 自定义规则） |
| `validation/auditor.py` | StageAuditor + TotalAuditor 审核层 |
| `agent_runtime/agent_adapter.py` | Agent 抽象接口（Mock / 真实 SDK） |
| `agent_runtime/checkpoint.py` | JSON 白盒 checkpoint 持久化 |
| `api/main.py` | FastAPI HTTP 服务 |
| `eval/trajectory_evaluator.py` | 执行轨迹评估器 |

---

## 安装

```bash
cd stockai_v5
pip install -r requirements.txt
```

依赖：
- fastapi >= 0.100.0
- uvicorn >= 0.23.0
- pydantic >= 2.0.0
- httpx >= 0.24.0
- pytest >= 7.0.0

---

## CLI 使用

### 基本运行

```bash
# 分析当天
python stockai_v5/run.py

# 指定日期
python stockai_v5/run.py --date 2026-05-29

# 静默模式（减少日志输出）
python stockai_v5/run.py --yolo
```

### 输出示例

```
2025-05-29 10:00:00 [INFO] [StockAI v5.1] 启动流水线，日期: 2026-05-29
2025-05-29 10:00:15 [INFO] 流水线状态: completed
2025-05-29 10:00:15 [INFO] Checkpoint: stockai_v5/data/checkpoint/xxx.json
2025-05-29 10:00:15 [INFO] 执行摘要: 32 条日志, 0 次重试, 4 次审核
```

---

## API 服务

### 启动服务

```bash
uvicorn stockai_v5.api.main:app --reload --port 8000
```

### 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/pipeline` | 创建流水线 |
| GET | `/api/v1/pipeline/{id}` | 查询状态 |
| GET | `/api/v1/pipeline/{id}/state` | 获取完整 checkpoint |
| POST | `/api/v1/pipeline/{id}/intervention` | 人工介入 |
| GET | `/api/v1/pipeline/{id}/eval` | 轨迹评估报告 |
| GET | `/api/v1/health` | 健康检查 |

### 示例

```bash
# 创建流水线
curl -X POST http://localhost:8000/api/v1/pipeline \
  -H "Content-Type: application/json" \
  -d '{"date": "2026-05-29"}'

# 查询状态
curl http://localhost:8000/api/v1/pipeline/{pipeline_id}

# 人工介入 continue
curl -X POST http://localhost:8000/api/v1/pipeline/{pipeline_id}/intervention \
  -H "Content-Type: application/json" \
  -d '{"decision": "continue"}'
```

---

## 配置系统

所有配置集中在 `config.py`，支持通过**环境变量**覆盖默认值。

### 环境变量映射

| 环境变量 | 默认值 | 说明 |
|----------|--------|------|
| `STOCKAI_PIPELINE_MAX_RETRIES` | 3 | Stage 最大重试次数 |
| `STOCKAI_PIPELINE_STAGE_TIMEOUT` | 0 | 单阶段超时秒数，**0 表示不限制** |
| `STOCKAI_PIPELINE_TIMEOUT` | 0 | 总超时秒数，**0 表示不限制** |
| `STOCKAI_CHECKPOINT_MAX_KEEP` | 100 | 保留 checkpoint 数量上限 |
| `STOCKAI_CHECKPOINT_AUTO_CLEANUP` | true | 是否自动清理旧 checkpoint |
| `STOCKAI_API_MAX_CONCURRENT` | 10 | API 最大并发后台任务数 |
| `STOCKAI_AUDITOR_MAX_DRAWDOWN` | 0.5 | 回测最大回撤阈值 |

### 代码中读取配置

```python
from stockai_v5.config import get_config

cfg = get_config()
print(cfg.pipeline.max_retries)  # 3
print(cfg.checkpoint.max_keep)   # 100
```

---

## 超时机制

**默认行为：不限制超时。** 流水线可以长时间运行，只要 Agent 正常响应就不会被强制终止。

如需开启超时保护，通过环境变量设置：

```bash
# 单阶段最多运行 5 分钟
export STOCKAI_PIPELINE_STAGE_TIMEOUT=300

# 整个流水线最多运行 2 小时
export STOCKAI_PIPELINE_TIMEOUT=7200

python stockai_v5/run.py
```

| 场景 | 建议配置 |
|------|----------|
| 本地开发 / 测试 | 默认值 0（不限制） |
| 生产环境（短任务） | stage=300, pipeline=3600 |
| 生产环境（长任务/深度分析） | stage=1800, pipeline=0 |

---

## 运行测试

```bash
# 运行全部测试
python -m pytest stockai_v5/tests/ -v

# 运行单个测试文件
python -m pytest stockai_v5/tests/test_state_machine.py -v
```

当前 64 个测试全部覆盖：
- State 序列化/反序列化
- StateMachine 各 Phase 流转
- ValidationEngine Schema + 规则校验
- StageAuditor / TotalAuditor 审核逻辑
- TrajectoryEvaluator 轨迹评估
- Checkpoint 保存/加载
- API 端点
- 集成测试（端到端流水线）

---

## 目录结构

```
stockai_v5/
├── __init__.py
├── config.py                   # 统一配置管理
├── exceptions.py               # 自定义异常体系
├── run.py                      # CLI 入口
├── requirements.txt
├── README.md
│
├── orchestrator/
│   ├── state.py                # PipelineState 定义
│   ├── state_machine.py        # 手写状态机
│   └── handlers/
│       └── stage_runner.py     # S1-S8 Stage 执行器
│
├── validation/
│   ├── engine.py               # 校验引擎
│   └── auditor.py              # 审核器
│
├── agent_runtime/
│   ├── checkpoint.py           # Checkpoint 管理
│   └── agent_adapter.py        # Agent 抽象接口
│
├── api/
│   └── main.py                 # FastAPI 服务
│
├── eval/
│   └── trajectory_evaluator.py # 轨迹评估器
│
└── tests/
    ├── test_framework.py       # 自定义 TDD 框架
    ├── test_state.py
    ├── test_state_machine.py
    ├── test_validation_engine.py
    ├── test_auditor.py
    ├── test_stage_runners.py
    ├── test_api.py
    ├── test_eval.py
    └── test_integration.py
```

---

## 扩展：接入真实 Agent SDK

当前使用 MockAgentAdapter。接入 OpenAI Agent SDK 时：

1. 实现 `AgentAdapter` 子类
2. 调用 `set_default_adapter(your_adapter)` 替换全局实例

```python
from stockai_v5.agent_runtime import AgentAdapter, set_default_adapter

class OpenAIAgentAdapter(AgentAdapter):
    async def run(self, prompt: str, persona: str = "") -> dict:
        # 调用 OpenAI Agent SDK
        ...

set_default_adapter(OpenAIAgentAdapter())
```

如需重试退避，使用包装器：

```python
from stockai_v5.agent_runtime import RetryableAgentAdapter, set_default_adapter

adapter = RetryableAgentAdapter(
    OpenAIAgentAdapter(),
    max_retries=5,
    base_delay=2.0
)
set_default_adapter(adapter)
```
