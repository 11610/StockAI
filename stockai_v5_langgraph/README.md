# StockAI Pipeline v5.0 (LangGraph)

基于 **LangGraph** 的金融分析 Agent 流水线系统。

## 架构概述

本项目基于 `StockAI_架构方案_v5.1_SDK与外部校验重构版.md` 中的业务逻辑，使用 **LangGraph** 作为编排引擎实现：

```
S1 宏观分析 -> S2 板块分析 -> S3 个股筛选 -> S4 计算验算
    -> S6 Fresh Context 审计 -> S7 回测验证 -> S5 总审核 -> S8 报告整合
```

### 核心特性

| 特性 | 实现 |
|------|------|
| **LangGraph 编排** | `StateGraph` + 条件边 + `MemorySaver` checkpoint |
| **Stage 内循环** | S1/S2/S3/S7: 执行→校验→审核闭环 |
| **外部校验引擎** | `ValidationEngine` 物理隔离，三级校验 |
| **L1/L2/L3 验证** | 规则校验 → Judge Agent → 交叉验证 |
| **Eval 评测体系** | 确定性评分 + 轨迹评估 |
| **FastAPI 服务** | REST API + 自动文档 |
| **JSON Checkpoint** | 白盒持久化，支持断点恢复 |

## 目录结构

```
stockai_v5_langgraph/
├── api/                           # FastAPI 服务层
│   ├── main.py                    # 主入口
│   ├── routers/
│   │   ├── pipeline.py            # 流水线 API
│   │   ├── eval.py                # Eval API
│   │   └── system.py              # 系统 API
│   ├── schemas.py                 # API Schema
│   └── dependencies.py            # 依赖注入
├── orchestrator/                  # LangGraph 编排层
│   ├── graph.py                   # StateGraph 定义
│   ├── state.py                   # PipelineState 定义
│   ├── schemas.py                 # Pydantic 产物 Schema
│   └── nodes/
│       └── stage_nodes.py         # S1-S8 节点实现
├── validation/                    # 外部校验引擎
│   └── engine.py                  # ValidationEngine + StageAuditor + TotalAuditor
├── eval/                          # Eval 评测体系
│   └── evaluator.py               # 三层评估金字塔
├── tools/                         # 工具层
│   ├── tool_wrapper.py            # MCP Tool Wrapper
│   ├── search.py                  # Web 搜索
│   └── browser.py                 # Playwright 浏览器
├── prompts/                       # Prompt 模板
│   ├── v2.3/                      # Stage prompts
│   └── auditors/                  # 审核 prompts
├── agent_runtime/
│   └── checkpoint.py              # JSON Checkpoint 管理器
├── tests/                         # 测试用例
├── deploy/                        # Docker 部署
│   ├── Dockerfile
│   └── docker-compose.yml
├── run.py                         # CLI 入口
└── requirements.txt
```

## 快速开始

### 1. 安装依赖

```bash
cd stockai_v5_langgraph
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env，填入 API Key
```

### 3. CLI 运行

```bash
# 完整流水线
python run.py --date 2026-05-29

# YOLO 模式（跳过校验）
python run.py --date 2026-05-29 --yolo

# 从断点恢复
python run.py --date 2026-05-29 --resume {pipeline_id}

# 执行后运行 Eval
python run.py --date 2026-05-29 --eval
```

### 4. FastAPI 服务

```bash
uvicorn api.main:app --reload

# 访问文档
open http://localhost:8000/docs

# 触发流水线
curl -X POST http://localhost:8000/api/v1/pipeline \
  -H "Content-Type: application/json" \
  -d '{"date": "2026-05-29"}'

# 查询状态
curl http://localhost:8000/api/v1/pipeline/{pipeline_id}

# 查看完整 checkpoint
curl http://localhost:8000/api/v1/pipeline/{pipeline_id}/state
```

### 5. Docker 部署

```bash
cd deploy
docker-compose up -d
```

## API 端点

| 方法 | 端点 | 说明 |
|------|------|------|
| POST | `/api/v1/pipeline` | 触发流水线 |
| GET | `/api/v1/pipeline/{id}` | 查询状态 |
| GET | `/api/v1/pipeline/{id}/state` | 完整状态（调试） |
| GET | `/api/v1/pipeline/{id}/products` | 产物列表 |
| GET | `/api/v1/pipeline/{id}/product/{stage}` | 指定阶段产物 |
| POST | `/api/v1/pipeline/{id}/intervention` | 人工干预 |
| GET | `/api/v1/eval/pipeline/{id}` | Eval 报告 |
| POST | `/api/v1/eval/run/{id}` | 触发 Eval |
| GET | `/api/v1/health` | 健康检查 |

## Stage 流程

```
[INIT]
  |
  v
S1.EXECUTE -> S1.VALIDATE -> [PASS: S1.AUDIT | FAIL: retry]
  |
  v (AUDIT PASS)
S2.EXECUTE -> S2.VALIDATE -> [PASS: S2.AUDIT | FAIL: retry]
  |
  v (AUDIT PASS)
S3.EXECUTE -> S3.VALIDATE -> [PASS: S3.AUDIT | FAIL: retry]
  |
  v (AUDIT PASS)
S5.TOTAL_AUDIT -> [PASS: S4 | FAIL: back to S1/S2/S3]
  |
  v
S4.EXECUTE -> S4.VALIDATE -> [PASS: S6 | FAIL: retry]
  |
  v
S6.EXECUTE -> S6.VALIDATE -> [PASS: S7 | FAIL: retry]
  |
  v
S7.EXECUTE -> S7.VALIDATE -> [PASS: S7.AUDIT | FAIL: retry]
  |
  v (AUDIT PASS)
S5.TOTAL_AUDIT (again) -> [PASS: S8 | FAIL: back]
  |
  v
S8.EXECUTE -> S8.VALIDATE -> [PASS: DONE | FAIL: retry]
```

## 测试

```bash
pytest tests/ -v
```

## 与 v5.1 方案的关系

本实现基于架构方案 v5.1 的**业务逻辑**（S1-S8 流程、L1/L2/L3 验证、外部校验引擎、Eval 体系），使用 **LangGraph** 替代方案中的手写状态机作为编排引擎：

| 维度 | v5.1 方案 (SDK+手写) | 本实现 (LangGraph) |
|------|---------------------|-------------------|
| 编排引擎 | 手写状态机 | `StateGraph` |
| 状态管理 | Python dataclass | `TypedDict` + `Annotated` |
| 断点恢复 | 自建 JSON checkpoint | `MemorySaver` + 自建 JSON |
| 校验层 | 独立 `ValidationEngine` | 独立 `ValidationEngine` |
| 业务逻辑 | S1-S8 + 内循环 + 总审核 | 完全一致 |

## License

MIT
