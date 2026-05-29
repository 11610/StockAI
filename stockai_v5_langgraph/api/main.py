"""
StockAI v5 - FastAPI 主入口
LangGraph Pipeline REST API 服务
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routers import pipeline, eval, system

app = FastAPI(
    title="StockAI Agent Pipeline v5.0 (LangGraph)",
    version="5.0.0",
    description="基于 LangGraph 的金融分析 Agent 流水线系统",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(pipeline.router)
app.include_router(eval.router)
app.include_router(system.router)


@app.get("/")
async def root():
    return {
        "name": "StockAI Pipeline v5.0 (LangGraph)",
        "version": "5.0.0",
        "docs": "/docs",
        "endpoints": {
            "pipeline": "/api/v1/pipeline",
            "eval": "/api/v1/eval",
            "health": "/api/v1/health",
        }
    }
