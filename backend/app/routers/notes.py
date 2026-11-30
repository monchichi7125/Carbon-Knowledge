"""笔记中心 API：Markdown 笔记、双向关联、复习计划。"""
from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text as sqltext
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import CaseStudy, Domain, KBFile, Note, Note, ReviewLog, Term
from ..schemas import NoteCreate, NoteDetailOut, NoteOut, NoteUpdate, ReviewCreate
from ..services.search import index_entity, remove_entity

router = APIRouter(prefix="/api/notes", tags=["笔记中心"])


def _sync_assocs(db: Session, note: Note, payload):
    data = payload if isinstance(payload, dict) else payload.model_dump(exclude_unset=True)
    mapping = {
        "domain_ids": (Domain, "domains"),
        "file_ids": (KBFile, "files"),
        "term_ids": (Term, "terms"),
        "case_ids": (CaseStudy, "cases"),
    }
    for key, (model, attr) in mapping.items():
        if key in data and data[key] is not None:
            setattr(note, attr, db.query(model).filter(model.id.in_(data[key])).all() if data[key] else [])
    if "linked_note_ids" in data and data["linked_note_ids"] is not None:
        ids = [i for i in data["linked_note_ids"] if i != note.id]
        db.execute(sqltext("DELETE FROM note_links WHERE source_id=:i"), {"i": note.id})
        for tid in ids:
            if db.query(Note).filter(Note.id == tid).first():
                db.execute(sqltext("INSERT OR IGNORE INTO note_links(source_id,target_id) VALUES(:a,:b)"),
                           {"a": note.id, "b": tid})


def _index_note(db: Session, n: Note):
    import re
    plain = re.sub(r"[#*`>\-\[\]()!|]", " ", n.content_md or "")
    index_entity(db, "note", n.id, n.title, plain, n.keywords or "")
    db.commit()


@router.get("/due")
def due_notes(db: Session = Depends(get_db), limit: int = 50):
    today = date.today()
    rows = db.query(Note).filter(Note.review_date != None, Note.review_date <= today) \
        .order_by(Note.review_date).limit(limit).all()
    return {"total": len(rows), "items": [NoteOut.model_validate(n) for n in rows]}


@router.get("")
def list_notes(db: Session = Depends(get_db), domain_id: int | None = None,
               note_type: str | None = None, q: str | None = None,
               skip: int = 0, limit: int = 200):
    query = db.query(Note)
    if domain_id:
        query = query.filter(Note.domains.any(Domain.id == domain_id))
    if note_type:
        query = query.filter(Note.note_type == note_type)
    if q:
        like = f"%{q}%"
        query = query.filter((Note.title.like(like)) | (Note.content_md.like(like)) |
                             (Note.keywords.like(like)))
    rows = query.order_by(Note.updated_at.desc()).offset(skip).limit(limit).all()
    return {"total": query.count(), "items": [NoteOut.model_validate(n) for n in rows]}


@router.post("", status_code=201)
def create_note(payload: NoteCreate, db: Session = Depends(get_db)):
    data = payload.model_dump(exclude={"domain_ids", "file_ids", "term_ids", "case_ids",
                                       "linked_note_ids"})
    n = Note(**data)
    db.add(n)
    db.flush()
    _sync_assocs(db, n, payload)
    db.commit()
    _index_note(db, n)
    return NoteOut.model_validate(n)


@router.get("/{note_id}")
def get_note(note_id: int, db: Session = Depends(get_db)):
    n = db.query(Note).filter(Note.id == note_id).first()
    if not n:
        raise HTTPException(404, "笔记不存在")
    out = NoteOut.model_validate(n).model_dump()
    out["files"] = [{"id": f.id, "title": f.title} for f in n.files]
    out["terms"] = [{"id": t.id, "term_zh": t.term_zh, "abbreviation": t.abbreviation}
                    for t in n.terms]
    out["cases"] = [{"id": c.id, "title": c.title} for c in n.cases]
    out["linked_notes"] = [{"id": x.id, "title": x.title} for x in n.linked_notes]
    logs = db.query(ReviewLog).filter(ReviewLog.note_id == note_id) \
        .order_by(ReviewLog.reviewed_at.desc()).limit(10).all()
    out["review_logs"] = [{"id": l.id, "reviewed_at": l.reviewed_at.isoformat(),
                           "result": l.result} for l in logs]
    return out


@router.put("/{note_id}")
def update_note(note_id: int, payload: NoteUpdate, db: Session = Depends(get_db)):
    n = db.query(Note).filter(Note.id == note_id).first()
    if not n:
        raise HTTPException(404, "笔记不存在")
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key.endswith("_ids"):
            continue
        if value is not None:
            setattr(n, key, value)
    n.updated_at = datetime.now()
    _sync_assocs(db, n, payload)
    remove_entity(db, "note", n.id)
    db.commit()
    _index_note(db, n)
    return NoteOut.model_validate(n)


@router.delete("/{note_id}")
def delete_note(note_id: int, db: Session = Depends(get_db)):
    n = db.query(Note).filter(Note.id == note_id).first()
    if not n:
        raise HTTPException(404, "笔记不存在")
    db.execute(sqltext("DELETE FROM note_links WHERE source_id=:i OR target_id=:i"), {"i": note_id})
    remove_entity(db, "note", note_id)
    db.delete(n)
    db.commit()
    return {"ok": True}


@router.post("/{note_id}/review", status_code=201)
def review_note(note_id: int, payload: ReviewCreate, db: Session = Depends(get_db)):
    n = db.query(Note).filter(Note.id == note_id).first()
    if not n:
        raise HTTPException(404, "笔记不存在")
    log = ReviewLog(note_id=note_id, result=payload.result,
                    next_review_date=payload.next_review_date)
    db.add(log)
    n.review_date = payload.next_review_date
    db.commit()
    return {"ok": True, "next_review_date": n.review_date}
