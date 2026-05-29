"""
FastAPI 主入口 —— StockAI Agent Pipeline v5.1
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from stockai_v5_kimi.api.routers import pipeline, eval as eval_router, system

app = FastAPI(
    title="StockAI Agent Pipeline v5.1",
    description="基于 OpenAI Agent SDK + 手写状态机的金融分析 Agent 流水线",
    version="1.1.0",
)

# CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(pipeline.router)
app.include_router(eval_router.router)
app.include_router(system.router)


@app.get("/")
async def root():
    return {
        "name": "StockAI Agent Pipeline v5.1",
        "version": "1.1.0",
        "docs": "/docs",
        "health": "/api/v1/health"
    }
