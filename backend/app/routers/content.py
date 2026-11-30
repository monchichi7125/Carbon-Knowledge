"""专业领域 / 术语 / 案例研究 API。"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text as sqltext
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Attachment, CaseStudy, Domain, KBFile, LearningTask, Note, Term
from ..schemas import (
    CaseCreate, CaseOut, CaseUpdate, DomainCreate, DomainOut, DomainUpdate,
    TermCreate, TermOut, TermUpdate,
)
from ..services.search import index_entity, remove_entity

router = APIRouter(prefix="/api", tags=["领域/术语/案例"])


# ==================== 专业领域 ====================

def _domain_tree(db: Session) -> list[dict]:
    rows = db.query(Domain).order_by(Domain.sort_order, Domain.id).all()
    items = [{"id": d.id, "name": d.name, "parent_id": d.parent_id, "icon": d.icon,
              "description": d.description, "sort_order": d.sort_order,
              "created_at": d.created_at.isoformat(), "children": []} for d in rows]
    by_id = {x["id"]: x for x in items}
    roots = []
    for x in items:
        if x["parent_id"] and x["parent_id"] in by_id:
            by_id[x["parent_id"]]["children"].append(x)
        else:
            roots.append(x)
    return roots


@router.get("/domains")
def list_domains(db: Session = Depends(get_db)):
    roots = _domain_tree(db)
    return {"total": db.query(Domain).count(), "items": roots}


@router.post("/domains", status_code=201)
def create_domain(payload: DomainCreate, db: Session = Depends(get_db)):
    if payload.parent_id and not db.query(Domain).filter(Domain.id == payload.parent_id).first():
        raise HTTPException(400, "父领域不存在")
    d = Domain(**payload.model_dump())
    db.add(d)
    db.commit()
    return {"id": d.id, "name": d.name}


@router.put("/domains/{domain_id}")
def update_domain(domain_id: int, payload: DomainUpdate, db: Session = Depends(get_db)):
    d = db.query(Domain).filter(Domain.id == domain_id).first()
    if not d:
        raise HTTPException(404, "领域不存在")
    data = payload.model_dump(exclude_unset=True)
    if data.get("parent_id") == domain_id:
        raise HTTPException(400, "领域不能以自身作为父级")
    for k, v in data.items():
        if v is not None:
            setattr(d, k, v)
    db.commit()
    return {"ok": True}


@router.delete("/domains/{domain_id}")
def delete_domain(domain_id: int, force: bool = False, db: Session = Depends(get_db)):
    d = db.query(Domain).filter(Domain.id == domain_id).first()
    if not d:
        raise HTTPException(404, "领域不存在")
    child_count = db.query(Domain).filter(Domain.parent_id == domain_id).count()
    counts = {
        "files": db.query(KBFile).filter(KBFile.domains.any(Domain.id == domain_id)).count(),
        "notes": db.query(Note).filter(Note.domains.any(Domain.id == domain_id)).count(),
        "cases": db.query(CaseStudy).filter(CaseStudy.domains.any(Domain.id == domain_id)).count(),
        "tasks": db.query(LearningTask).filter(LearningTask.domains.any(Domain.id == domain_id)).count(),
        "terms": db.query(Term).filter(Term.domain_id == domain_id).count(),
    }
    if not force and (child_count or any(counts.values())):
        raise HTTPException(409, {"message": "该领域仍有关联内容，请先迁移或使用 force=true 强制删除",
                                  "children": child_count, "counts": counts})
    for child in db.query(Domain).filter(Domain.parent_id == domain_id).all():
        child.parent_id = d.parent_id
    db.execute(sqltext("DELETE FROM file_domains WHERE domain_id=:i"), {"i": domain_id})
    db.execute(sqltext("DELETE FROM note_domains WHERE domain_id=:i"), {"i": domain_id})
    db.execute(sqltext("DELETE FROM case_domains WHERE domain_id=:i"), {"i": domain_id})
    db.execute(sqltext("DELETE FROM task_domains WHERE domain_id=:i"), {"i": domain_id})
    db.delete(d)
    db.commit()
    return {"ok": True, "removed": domain_id}


@router.get("/domains/{domain_id}/overview")
def domain_overview(domain_id: int, db: Session = Depends(get_db)):
    d = db.query(Domain).filter(Domain.id == domain_id).first()
    if not d:
        raise HTTPException(404, "领域不存在")
    files = db.query(KBFile).filter(KBFile.domains.any(Domain.id == domain_id)).all()
    notes = db.query(Note).filter(Note.domains.any(Domain.id == domain_id)).all()
    cases = db.query(CaseStudy).filter(CaseStudy.domains.any(Domain.id == domain_id)).all()
    tasks = db.query(LearningTask).filter(LearningTask.domains.any(Domain.id == domain_id)).all()
    terms = db.query(Term).filter(Term.domain_id == domain_id).all()
    progress = round(sum(t.progress for t in tasks) / len(tasks), 1) if tasks else 0
    return {
        "domain": {"id": d.id, "name": d.name, "icon": d.icon, "description": d.description},
        "counts": {"files": len(files), "notes": len(notes), "cases": len(cases),
                   "tasks": len(tasks), "terms": len(terms)},
        "progress": progress,
        "files": [{"id": f.id, "title": f.title, "file_type": f.file_type} for f in files[:20]],
        "notes": [{"id": n.id, "title": n.title} for n in notes[:20]],
        "cases": [{"id": c.id, "title": c.title} for c in cases[:20]],
        "tasks": [{"id": t.id, "title": t.title, "progress": t.progress} for t in tasks[:20]],
        "terms": [{"id": t.id, "term_zh": t.term_zh, "abbreviation": t.abbreviation} for t in terms],
    }


# ==================== 专业术语 ====================

@router.get("/terms")
def list_terms(db: Session = Depends(get_db), q: str | None = None,
               category: str | None = None, domain_id: int | None = None,
               limit: int = 300):
    query = db.query(Term)
    if q:
        like = f"%{q}%"
        query = query.filter((Term.term_zh.like(like)) | (Term.term_en.like(like)) |
                             (Term.abbreviation.like(like)) | (Term.definition.like(like)))
    if category:
        query = query.filter(Term.category == category)
    if domain_id:
        query = query.filter(Term.domain_id == domain_id)
    rows = query.order_by(Term.term_zh).limit(limit).all()
    return {"total": query.count(), "items": [TermOut.model_validate(t) for t in rows]}


@router.post("/terms", status_code=201)
def create_term(payload: TermCreate, db: Session = Depends(get_db)):
    data = payload.model_dump(exclude={"related_ids"})
    t = Term(**data)
    db.add(t)
    db.flush()
    for rid in payload.related_ids:
        if db.query(Term).filter(Term.id == rid).first():
            db.execute(sqltext("INSERT OR IGNORE INTO term_relations(term_id,related_id) VALUES(:a,:b)"),
                       {"a": t.id, "b": rid})
    db.commit()
    index_entity(db, "term", t.id, " ".join([t.term_zh, t.term_en, t.abbreviation]),
                 t.definition, t.formula or t.unit)
    db.commit()
    return TermOut.model_validate(t)


@router.put("/terms/{term_id}")
def update_term(term_id: int, payload: TermUpdate, db: Session = Depends(get_db)):
    t = db.query(Term).filter(Term.id == term_id).first()
    if not t:
        raise HTTPException(404, "术语不存在")
    for k, v in payload.model_dump(exclude_unset=True).items():
        if k == "related_ids":
            continue
        if v is not None:
            setattr(t, k, v)
    if payload.related_ids is not None:
        db.execute(sqltext("DELETE FROM term_relations WHERE term_id=:i"), {"i": term_id})
        for rid in payload.related_ids:
            if rid != term_id and db.query(Term).filter(Term.id == rid).first():
                db.execute(sqltext("INSERT OR IGNORE INTO term_relations(term_id,related_id) VALUES(:a,:b)"),
                           {"a": term_id, "b": rid})
    remove_entity(db, "term", term_id)
    db.commit()
    index_entity(db, "term", t.id, " ".join([t.term_zh, t.term_en, t.abbreviation]),
                 t.definition, t.formula or t.unit)
    db.commit()
    return TermOut.model_validate(t)


@router.delete("/terms/{term_id}")
def delete_term(term_id: int, db: Session = Depends(get_db)):
    t = db.query(Term).filter(Term.id == term_id).first()
    if not t:
        raise HTTPException(404, "术语不存在")
    db.execute(sqltext("DELETE FROM term_relations WHERE term_id=:i OR related_id=:i"), {"i": term_id})
    remove_entity(db, "term", term_id)
    db.delete(t)
    db.commit()
    return {"ok": True}


# ==================== 案例研究 ====================

def _sync_case(db: Session, c: CaseStudy, data: dict):
    mapping = {
        "domain_ids": (Domain, "domains"),
        "file_ids": (KBFile, "files"),
        "term_ids": (Term, "terms"),
        "note_ids": (Note, "notes"),
    }
    for key, (model, attr) in mapping.items():
        if key in data and data[key] is not None:
            setattr(c, attr, db.query(model).filter(model.id.in_(data[key])).all() if data[key] else [])
    if "attachment_file_ids" in data and data["attachment_file_ids"] is not None:
        db.query(Attachment).filter(Attachment.case_id == c.id).delete()
        for fid in data["attachment_file_ids"]:
            if db.query(KBFile).filter(KBFile.id == fid).first():
                db.add(Attachment(case_id=c.id, file_id=fid))


def _case_out(db: Session, c: CaseStudy) -> dict:
    out = CaseOut.model_validate(c).model_dump()
    return out


@router.get("/cases")
def list_cases(db: Session = Depends(get_db), domain_id: int | None = None,
               industry: str | None = None, q: str | None = None, limit: int = 200):
    query = db.query(CaseStudy)
    if domain_id:
        query = query.filter(CaseStudy.domains.any(Domain.id == domain_id))
    if industry:
        query = query.filter(CaseStudy.industry == industry)
    if q:
        like = f"%{q}%"
        query = query.filter((CaseStudy.title.like(like)) | (CaseStudy.objective.like(like)) |
                             (CaseStudy.results.like(like)))
    rows = query.order_by(CaseStudy.updated_at.desc()).limit(limit).all()
    return {"total": query.count(), "items": [_case_out(db, c) for c in rows]}


@router.post("/cases", status_code=201)
def create_case(payload: CaseCreate, db: Session = Depends(get_db)):
    data = payload.model_dump(exclude={"domain_ids", "file_ids", "term_ids", "note_ids",
                                       "attachment_file_ids"})
    c = CaseStudy(**data)
    db.add(c)
    db.flush()
    _sync_case(db, c, payload.model_dump())
    db.commit()
    body = " ".join([c.objective, c.standards_used, c.data_sources, c.calculation, c.results])
    index_entity(db, "case", c.id, c.title, body, c.industry)
    db.commit()
    return _case_out(db, c)


@router.get("/cases/{case_id}")
def get_case(case_id: int, db: Session = Depends(get_db)):
    c = db.query(CaseStudy).filter(CaseStudy.id == case_id).first()
    if not c:
        raise HTTPException(404, "案例不存在")
    out = _case_out(db, c)
    out["files"] = [{"id": f.id, "title": f.title} for f in c.files]
    out["terms"] = [{"id": t.id, "term_zh": t.term_zh} for t in c.terms]
    out["notes"] = [{"id": n.id, "title": n.title} for n in c.notes]
    out["attachments"] = [{"id": a.file.id, "title": a.file.title, "label": a.label}
                          for a in c.attachments]
    return out


@router.put("/cases/{case_id}")
def update_case(case_id: int, payload: CaseUpdate, db: Session = Depends(get_db)):
    c = db.query(CaseStudy).filter(CaseStudy.id == case_id).first()
    if not c:
        raise HTTPException(404, "案例不存在")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        if k.endswith("_ids"):
            continue
        if v is not None:
            setattr(c, k, v)
    c.updated_at = datetime.now()
    _sync_case(db, c, data)
    remove_entity(db, "case", case_id)
    db.commit()
    body = " ".join([c.objective, c.standards_used, c.data_sources, c.calculation, c.results])
    index_entity(db, "case", c.id, c.title, body, c.industry)
    db.commit()
    return _case_out(db, c)


@router.delete("/cases/{case_id}")
def delete_case(case_id: int, db: Session = Depends(get_db)):
    c = db.query(CaseStudy).filter(CaseStudy.id == case_id).first()
    if not c:
        raise HTTPException(404, "案例不存在")
    remove_entity(db, "case", case_id)
    db.delete(c)
    db.commit()
    return {"ok": True}
