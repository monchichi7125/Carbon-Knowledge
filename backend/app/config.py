"""全局配置：路径与运行参数，全部可通过环境变量覆盖。"""
from __future__ import annotations

import os
from pathlib import Path

# 项目根目录 carbon-knowledge-hub/
BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))).resolve()
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(DATA_DIR / "uploads"))).resolve()
BACKUP_DIR = Path(os.getenv("BACKUP_DIR", str(DATA_DIR / "backups"))).resolve()
DB_PATH = Path(os.getenv("DB_PATH", str(DATA_DIR / "kb.db"))).resolve()
_WEB_ASSETS = BASE_DIR / "web_assets"
_DIST = BASE_DIR / "frontend" / "dist"
FRONTEND_DIST = Path(os.getenv(
    "FRONTEND_DIST",
    str(_WEB_ASSETS if _WEB_ASSETS.exists() else _DIST),
)).resolve()

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DB_PATH}")
STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local")  # local | (future) s3
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8765"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "200"))

for _d in (DATA_DIR, UPLOAD_DIR, BACKUP_DIR):
    _d.mkdir(parents=True, exist_ok=True)
