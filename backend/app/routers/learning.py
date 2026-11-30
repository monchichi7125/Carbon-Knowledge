"""学习中心 API：学习路线 / 阶段 / 任务 / 进度统计。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Domain, LearningPath, LearningStage, LearningTask, Note
from ..schemas import PathCreate, PathOut, PathUpdate, StageCreate, StageOut, StageUpdate, TaskCreate, TaskOut, TaskUpdate

router = APIRouter(prefix="/api/learning", tags=["学习中心"])


def _sync_task(db: Session, t: LearningTask, data: dict):
    if "domain_ids" in data and data["domain_ids"] is not None:
        t.domains = db.query(Domain).filter(Domain.id.in_(data["domain_ids"])).all() if data["domain_ids"] else []
    if "note_ids" in data and data["note_ids"] is not None:
        t.notes = db.query(Note).filter(Note.id.in_(data["note_ids"])).all() if data["note_ids"] else []


def _task_out(t: LearningTask) -> dict:
    return {
        "id": t.id, "stage_id": t.stage_id, "title": t.title,
        "planned_start": t.planned_start.isoformat() if t.planned_start else None,
        "planned_end": t.planned_end.isoformat() if t.planned_end else None,
        "actual_end": t.actual_end.isoformat() if t.actual_end else None,
        "est_hours": t.est_hours, "actual_hours": t.actual_hours,
        "progress": t.progress, "mastery": t.mastery, "outcome": t.outcome,
        "domains": [{"id": d.id, "name": d.name} for d in t.domains],
        "note_ids": [n.id for n in t.notes],
    }


def _stage_out(s: LearningStage) -> dict:
    return {"id": s.id, "path_id": s.path_id, "title": s.title,
            "sort_order": s.sort_order, "tasks": [_task_out(t) for t in s.tasks]}


def _path_out(p: LearningPath) -> dict:
    return {"id": p.id, "title": p.title, "description": p.description,
            "status": p.status, "stages": [_stage_out(s) for s in p.stages]}


@router.get("/paths")
def list_paths(db: Session = Depends(get_db)):
    rows = db.query(LearningPath).order_by(LearningPath.id).all()
    return {"total": len(rows), "items": [_path_out(p) for p in rows]}


@router.post("/paths", status_code=201)
def create_path(payload: PathCreate, db: Session = Depends(get_db)):
    p = LearningPath(**payload.model_dump())
    db.add(p)
    db.commit()
    return _path_out(p)


@router.put("/paths/{path_id}")
def update_path(path_id: int, payload: PathUpdate, db: Session = Depends(get_db)):
    p = db.query(LearningPath).filter(LearningPath.id == path_id).first()
    if not p:
        raise HTTPException(404, "学习路线不存在")
    for k, v in payload.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(p, k, v)
    db.commit()
    return _path_out(p)


@router.delete("/paths/{path_id}")
def delete_path(path_id: int, db: Session = Depends(get_db)):
    p = db.query(LearningPath).filter(LearningPath.id == path_id).first()
    if not p:
        raise HTTPException(404, "学习路线不存在")
    db.delete(p)
    db.commit()
    return {"ok": True}


@router.post("/stages", status_code=201)
def create_stage(payload: StageCreate, db: Session = Depends(get_db)):
    if not db.query(LearningPath).filter(LearningPath.id == payload.path_id).first():
        raise HTTPException(400, "学习路线不存在")
    s = LearningStage(**payload.model_dump())
    db.add(s)
    db.commit()
    return _stage_out(s)


@router.put("/stages/{stage_id}")
def update_stage(stage_id: int, payload: StageUpdate, db: Session = Depends(get_db)):
    s = db.query(LearningStage).filter(LearningStage.id == stage_id).first()
    if not s:
        raise HTTPException(404, "学习阶段不存在")
    for k, v in payload.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(s, k, v)
    db.commit()
    return _stage_out(s)


@router.delete("/stages/{stage_id}")
def delete_stage(stage_id: int, db: Session = Depends(get_db)):
    s = db.query(LearningStage).filter(LearningStage.id == stage_id).first()
    if not s:
        raise HTTPException(404, "学习阶段不存在")
    db.delete(s)
    db.commit()
    return {"ok": True}


@router.get("/tasks")
def list_tasks(db: Session = Depends(get_db), domain_id: int | None = None, limit: int = 500):
    query = db.query(LearningTask)
    if domain_id:
        query = query.filter(LearningTask.domains.any(Domain.id == domain_id))
    rows = query.limit(limit).all()
    return {"total": query.count(), "items": [_task_out(t) for t in rows]}


@router.post("/tasks", status_code=201)
def create_task(payload: TaskCreate, db: Session = Depends(get_db)):
    if not db.query(LearningStage).filter(LearningStage.id == payload.stage_id).first():
        raise HTTPException(400, "学习阶段不存在，请先创建阶段")
    data = payload.model_dump(exclude={"domain_ids", "note_ids"})
    t = LearningTask(**data)
    db.add(t)
    db.flush()
    _sync_task(db, t, payload.model_dump())
    db.commit()
    return _task_out(t)


@router.put("/tasks/{task_id}")
def update_task(task_id: int, payload: TaskUpdate, db: Session = Depends(get_db)):
    t = db.query(LearningTask).filter(LearningTask.id == task_id).first()
    if not t:
        raise HTTPException(404, "学习任务不存在")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        if k in ("domain_ids", "note_ids"):
            continue
        if v is not None:
            setattr(t, k, v)
    _sync_task(db, t, data)
    db.commit()
    return _task_out(t)


@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, db: Session = Depends(get_db)):
    t = db.query(LearningTask).filter(LearningTask.id == task_id).first()
    if not t:
        raise HTTPException(404, "学习任务不存在")
    db.delete(t)
    db.commit()
    return {"ok": True}


@router.get("/stats")
def learning_stats(db: Session = Depends(get_db)):
    tasks = db.query(LearningTask).all()
    if not tasks:
        return {"total": 0, "completed": 0, "avg_progress": 0, "total_hours": 0,
                "by_mastery": {}, "by_domain": []}
    completed = sum(1 for t in tasks if t.progress >= 100)
    mastery: dict[str, int] = {}
    for t in tasks:
        mastery[t.mastery] = mastery.get(t.mastery, 0) + 1
    domain_stats = {}
    for t in tasks:
        for d in t.domains:
            key = d.name
            if key not in domain_stats:
                domain_stats[key] = {"total": 0, "sum": 0}
            domain_stats[key]["total"] += 1
            domain_stats[key]["sum"] += t.progress
    return {
        "total": len(tasks),
        "completed": completed,
        "avg_progress": round(sum(t.progress for t in tasks) / len(tasks), 1),
        "total_hours": round(sum(t.actual_hours for t in tasks), 1),
        "by_mastery": mastery,
        "by_domain": [{"name": k, "avg_progress": round(v["sum"] / v["total"], 1), "total": v["total"]}
                      for k, v in domain_stats.items()],
    }
