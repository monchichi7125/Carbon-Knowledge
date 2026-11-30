"""Carbon Knowledge Hub — FastAPI 应用入口。"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIST
from .database import init_fts
from .routers import content, files, learning, notes, system
from . import models  # noqa: F401  确保模型注册

app = FastAPI(
    title="Carbon Knowledge Hub API",
    version="1.0.0",
    description="个人双碳专业知识管理平台 · 本地优先 · 数据持久化",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(files.router)
app.include_router(notes.router)
app.include_router(content.router)
app.include_router(learning.router)
app.include_router(system.router)


@app.on_event("startup")
def startup():
    init_fts()


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "Carbon Knowledge Hub", "version": "1.0.0"}


@app.exception_handler(Exception)
async def unhandled_exception(request, exc):
    return JSONResponse(status_code=500, content={"detail": f"服务器内部错误: {type(exc).__name__}: {exc}"})


# ---------- 静态前端托管（构建后） ----------
if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(404, "接口不存在")
    index = FRONTEND_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({
        "message": "Carbon Knowledge Hub API 正在运行，但前端尚未构建。",
        "hint": "请先执行 frontend 目录下的 npm install && npm run build",
        "docs": "/docs",
    })
