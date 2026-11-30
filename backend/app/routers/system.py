"""全局检索 / 知识图谱 / Dashboard / 备份恢复 / 系统设置 API。"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import text as sqltext
from sqlalchemy.orm import Session

from ..config import BACKUP_DIR, DB_PATH
from ..database import get_db
from ..models import (
    CaseStudy, Domain, KBFile, LearningTask, Note, ReviewLog, Setting, Term,
)
from ..schemas import SearchRequest, SettingUpdate
from ..services.backup import create_backup, export_files, list_backups, restore_backup
from ..services.search import reindex_all, search as fts_search

router = APIRouter(prefix="/api", tags=["检索/系统"])


# ==================== 全局搜索 ====================

@router.get("/search")
def global_search(q: str = "", types: str = "", domain_id: int | None = None,
                  limit: int = 50, db: Session = Depends(get_db)):
    if not q.strip():
        return {"total": 0, "items": []}
    type_list = [x for x in types.split(",") if x] if types else []
    results = fts_search(db, q, type_list or None, limit)
    if domain_id:
        filtered = []
        for r in results:
            table = {"file": "file_domains", "note": "note_domains", "case": "case_domains"}.get(r["ref_type"])
            key = {"file": "file_id", "note": "note_id", "case": "case_id"}.get(r["ref_type"])
            if table:
                row = db.execute(sqltext(
                    f"SELECT 1 FROM {table} WHERE {key}=:i AND domain_id=:d"
                ), {"i": r["ref_id"], "d": domain_id}).fetchone()
                if row:
                    filtered.append(r)
            elif r["ref_type"] == "term":
                t = db.query(Term).filter(Term.id == r["ref_id"], Term.domain_id == domain_id).first()
                if t:
                    filtered.append(r)
        results = filtered
    return {"total": len(results), "items": results}


# ==================== 知识关联图谱 ====================

@router.get("/graph")
def knowledge_graph(limit: int = 120, db: Session = Depends(get_db)):
    nodes: list[dict] = []
    edges: list[dict] = []
    label_map = {
        "file": (KBFile, "title"), "note": (Note, "title"),
        "case": (CaseStudy, "title"), "term": (Term, "term_zh"),
        "domain": (Domain, "name"), "task": (LearningTask, "title"),
    }
    for rtype, (model, col) in label_map.items():
        rows = db.query(model).limit(limit).all()
        for row in rows:
            nodes.append({"id": f"{rtype}:{row.id}", "type": rtype,
                          "label": str(getattr(row, col))[:40]})
    pair_tables = [
        ("file_domains", "file_id", "domain_id", "文件-领域"),
        ("note_domains", "note_id", "domain_id", "笔记-领域"),
        ("case_domains", "case_id", "domain_id", "案例-领域"),
        ("task_domains", "task_id", "domain_id", "任务-领域"),
    ]
    for table, a, b, label in pair_tables:
        for row in db.execute(sqltext(f"SELECT {a}, {b} FROM {table} LIMIT 2000")):
            edges.append({"source": f"{a.split('_')[0]}:{row[0]}",
                          "target": f"domain:{row[1]}", "relation": label})
    for table, a, b, label in [
        ("note_files", "note_id", "file_id", "笔记-引用文件"),
        ("note_terms", "note_id", "term_id", "笔记-术语"),
        ("note_cases", "note_id", "case_id", "笔记-案例"),
        ("note_links", "source_id", "target_id", "笔记互链"),
        ("case_files", "case_id", "file_id", "案例-文件"),
        ("case_terms", "case_id", "term_id", "案例-术语"),
        ("task_notes", "task_id", "note_id", "任务-笔记"),
    ]:
        type_a = "note" if a.startswith("note") else ("case" if a.startswith("case") else "task")
        type_b = "note" if b.startswith("note") else ("file" if b.startswith("file") else
                 ("term" if b.startswith("term") else "case"))
        for row in db.execute(sqltext(f"SELECT {a}, {b} FROM {table} LIMIT 2000")):
            edges.append({"source": f"{type_a}:{row[0]}", "target": f"{type_b}:{row[1]}",
                          "relation": label})
    valid = {n["id"] for n in nodes}
    edges = [e for e in edges if e["source"] in valid and e["target"] in valid]
    return {"nodes": nodes, "edges": edges}


# ==================== 首页 Dashboard ====================

@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    today = date.today()
    domains = db.query(Domain).all()
    task_count = db.query(LearningTask).count()
    due_count = db.query(Note).filter(Note.review_date != None, Note.review_date <= today).count()
    return {
        "stats": {
            "domains": db.query(Domain).filter(Domain.parent_id.is_(None)).count(),
            "subdomains": len(domains) - db.query(Domain).filter(Domain.parent_id.is_(None)).count(),
            "files": db.query(KBFile).count(),
            "notes": db.query(Note).count(),
            "tasks": task_count,
            "cases": db.query(CaseStudy).count(),
            "terms": db.query(Term).count(),
            "due_review": due_count,
        },
        "recent_files": [
            {"id": f.id, "title": f.title, "file_type": f.file_type,
             "uploaded_at": f.uploaded_at.isoformat()}
            for f in db.query(KBFile).order_by(KBFile.uploaded_at.desc()).limit(6).all()
        ],
        "recent_notes": [
            {"id": n.id, "title": n.title, "updated_at": n.updated_at.isoformat(),
             "understanding": n.understanding}
            for n in db.query(Note).order_by(Note.updated_at.desc()).limit(6).all()
        ],
        "recent_learning": [
            {"id": t.id, "title": t.title, "progress": t.progress, "mastery": t.mastery}
            for t in db.query(LearningTask).order_by(LearningTask.id.desc()).limit(6).all()
        ],
        "due_notes": [
            {"id": n.id, "title": n.title, "review_date": n.review_date.isoformat()}
            for n in db.query(Note).filter(Note.review_date != None, Note.review_date <= today)
            .order_by(Note.review_date).limit(6).all()
        ],
        "domain_progress": [
            {"id": d.id, "name": d.name,
             "files": db.query(KBFile).filter(KBFile.domains.any(Domain.id == d.id)).count(),
             "notes": db.query(Note).filter(Note.domains.any(Domain.id == d.id)).count(),
             "tasks": db.query(LearningTask).filter(LearningTask.domains.any(Domain.id == d.id)).count(),
             "progress": (lambda ts: round(sum(t.progress for t in ts) / len(ts), 1)
                          if ts else 0)(db.query(LearningTask)
                                        .filter(LearningTask.domains.any(Domain.id == d.id)).all())}
            for d in db.query(Domain).filter(Domain.parent_id.is_(None)).all()
        ],
    }


# ==================== 系统设置 / 备份 / 导出 ====================

@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    return {s.key: s.value for s in db.query(Setting).all()}


@router.put("/settings/{key}")
def update_setting(key: str, payload: SettingUpdate, db: Session = Depends(get_db)):
    s = db.query(Setting).filter(Setting.key == key).first()
    if not s:
        s = Setting(key=key)
        db.add(s)
    s.value = payload.value
    db.commit()
    return {"key": key, "value": s.value}


@router.get("/system/backups")
def backups():
    return {"items": list_backups()}


@router.post("/system/backup")
def backup(db: Session = Depends(get_db)):
    p = create_backup(db)
    return {"ok": True, "name": p.name, "size": p.stat().st_size}


class RestoreRequest(BaseModel):
    name: str


@router.post("/system/restore")
def restore(payload: RestoreRequest):
    if "/" in payload.name or "\\" in payload.name or ".." in payload.name:
        raise HTTPException(400, "非法备份文件名")
    p = BACKUP_DIR / payload.name
    try:
        return {"ok": True, **restore_backup(p)}
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc))


class ExportRequest(BaseModel):
    file_ids: list[int]


@router.post("/system/export")
def export(payload: ExportRequest, db: Session = Depends(get_db)):
    p = export_files(db, payload.file_ids)
    return FileResponse(p, filename=p.name, media_type="application/zip")


@router.post("/system/reindex")
def reindex(db: Session = Depends(get_db)):
    return {"ok": True, "counts": reindex_all(db)}


@router.post("/ai/search")
def ai_search(payload: SearchRequest):
    """预留 AI 知识检索接口：第一阶段不调用任何付费 API。"""
    raise HTTPException(501, "AI 检索接口已预留，第一阶段未启用。本地关键词检索请使用 /api/search。")
