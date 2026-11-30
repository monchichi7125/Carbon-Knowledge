"""备份 / 恢复 / 批量导出服务。"""
from __future__ import annotations

import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import BACKUP_DIR, DATA_DIR, DB_PATH, UPLOAD_DIR
from ..database import engine


def create_backup(db: Session) -> Path:
    """生成包含数据库一致性快照与全部上传文件的 zip 包。"""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = BACKUP_DIR / f"backup_{ts}.zip"
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        snap = tmp / "kb.db"
        # 在线备份，保证 WAL 模式下的一致性
        src = sqlite3.connect(str(DB_PATH))
        dst = sqlite3.connect(str(snap))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(snap, "kb.db")
            if UPLOAD_DIR.exists():
                for p in UPLOAD_DIR.rglob("*"):
                    if p.is_file():
                        zf.write(p, "uploads/" + str(p.relative_to(UPLOAD_DIR)).replace("\\", "/"))
            zf.writestr("manifest.txt", f"Carbon Knowledge Hub backup\ncreated: {datetime.now()}\n")
    db.execute(text("INSERT OR REPLACE INTO settings(key,value) VALUES('last_backup',:v)"),
               {"v": out.name})
    db.commit()
    return out


def list_backups() -> list[dict]:
    items = []
    for p in sorted(BACKUP_DIR.glob("backup_*.zip"), reverse=True):
        stat = p.stat()
        items.append({"name": p.name, "size": stat.st_size,
                      "created": datetime.fromtimestamp(stat.st_mtime).isoformat()})
    return items


def restore_backup(zip_path: Path) -> dict:
    """从备份包恢复数据库与上传文件（原 uploads 保留为 uploads_old_*）。"""
    if not zip_path.exists() or zip_path.suffix.lower() != ".zip":
        raise ValueError("备份文件不存在或格式错误")
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        if "kb.db" not in names:
            raise ValueError("备份包中缺少 kb.db，无法恢复")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            zf.extract("kb.db", tmp)
            engine.dispose()
            # 保留旧库以便误恢复时回滚
            old_db = DB_PATH.with_suffix(".db.before_restore")
            if DB_PATH.exists():
                Path(DB_PATH).replace(old_db)
            Path(tmp / "kb.db").replace(DB_PATH)
            restored_files = 0
            if UPLOAD_DIR.exists():
                old_uploads = UPLOAD_DIR.parent / f"uploads_old_{datetime.now():%Y%m%d_%H%M%S}"
                UPLOAD_DIR.replace(old_uploads)
            UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
            for info in zf.infolist():
                if info.filename.startswith("uploads/") and not info.is_dir():
                    target = UPLOAD_DIR / info.filename[len("uploads/"):]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info) as src, open(target, "wb") as dst:
                        dst.write(src.read())
                    restored_files += 1
    return {"database": str(DB_PATH), "files": restored_files,
            "note": "原数据库保留为 kb.db.before_restore，原文件目录保留为 uploads_old_*"}


def export_files(db: Session, file_ids: list[int]) -> Path:
    """按文件 ID 批量导出原始文件为 zip。"""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = BACKUP_DIR / f"export_{ts}.zip"
    rows = db.execute(text("SELECT id, original_name, storage_path FROM files")).fetchall()
    wanted = set(file_ids)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for row in rows:
            fid, name, rel = row
            if fid not in wanted:
                continue
            p = DATA_DIR / rel
            if not p.exists():
                p = Path(rel)
            if p.exists():
                zf.write(p, f"{fid}_{Path(name).name}")
    return out
