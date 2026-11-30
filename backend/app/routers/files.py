"""文件中心 API：上传/下载/预览/重命名/删除/全文提取/关联。"""
from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text as sqltext
from sqlalchemy.orm import Session

from ..config import MAX_UPLOAD_MB, UPLOAD_DIR
from ..database import get_db
from ..models import Domain, FileExtract, KBFile, Note, Term
from ..schemas import FileCreate, FileOut, FileUpdate, RenameRequest
from ..services.extract import extract_text
from ..services.search import index_entity, remove_entity

router = APIRouter(prefix="/api/files", tags=["文件中心"])

TYPE_BY_SUFFIX = {
    ".pdf": "PDF", ".ppt": "PPT", ".pptx": "PPT", ".doc": "Word", ".docx": "Word",
    ".xls": "Excel", ".xlsx": "Excel", ".png": "图片", ".jpg": "图片", ".jpeg": "图片",
    ".gif": "图片", ".webp": "图片", ".txt": "文本", ".md": "文本", ".csv": "数据",
}


def _sync_domains(db: Session, obj, ids: list[int]):
    obj.domains = db.query(Domain).filter(Domain.id.in_(ids)).all() if ids else []


def _sync_notes(db: Session, obj, ids: list[int]):
    obj.notes = db.query(Note).filter(Note.id.in_(ids)).all() if ids else []


def _extract_and_index(db: Session, f: KBFile):
    path = _resolve(f.storage_path)
    if not path.exists():
        return
    body, pages, extractor = extract_text(path, f.file_type)
    if f.extract:
        f.extract.extracted_text = body
        f.extract.extractor = extractor
        f.extract.page_count = pages
        f.extract.extracted_at = datetime.now()
    else:
        f.extract = FileExtract(extracted_text=body, extractor=extractor, page_count=pages)
    index_entity(db, "file", f.id, f.title, f.file_no + " " + f.issuer + "\n" + body,
                 " ".join([f.version, f.region, f.file_type]))
    db.commit()


def _resolve(rel: str) -> Path:
    p = Path(rel)
    return p if p.is_absolute() else UPLOAD_DIR.parent / p


def file_to_out(db: Session, f: KBFile) -> FileOut:
    data = FileOut.model_validate(f).model_dump()
    ext = db.query(FileExtract).filter(FileExtract.file_id == f.id).first()
    data["extract_status"] = (
        "已提取" if ext and ext.extracted_text and not ext.extracted_text.startswith("[提取失败")
        else ("提取失败" if ext and ext.extracted_text.startswith("[提取失败") else "无正文")
    )
    data["extract_length"] = len(ext.extracted_text) if ext and ext.extracted_text else 0
    return FileOut.model_validate(data)


@router.get("")
def list_files(
    db: Session = Depends(get_db),
    file_type: str | None = None,
    domain_id: int | None = None,
    validity: str | None = None,
    q: str | None = None,
    skip: int = 0,
    limit: int = 200,
):
    query = db.query(KBFile)
    if file_type:
        query = query.filter(KBFile.file_type == file_type)
    if validity:
        query = query.filter(KBFile.validity == validity)
    if domain_id:
        query = query.filter(KBFile.domains.any(Domain.id == domain_id))
    if q:
        like = f"%{q}%"
        query = query.filter(
            (KBFile.title.like(like)) | (KBFile.file_no.like(like)) | (KBFile.issuer.like(like))
        )
    rows = query.order_by(KBFile.uploaded_at.desc()).offset(skip).limit(limit).all()
    return {"total": query.count(), "items": [file_to_out(db, f) for f in rows]}


@router.post("/upload", status_code=201)
def upload_file(
    file: UploadFile = File(...),
    title: str | None = Form(None),
    file_no: str = Form(""),
    domain_ids: str = Form("[]"),
    issuer: str = Form(""),
    publish_date: str = Form(""),
    version: str = Form(""),
    source_url: str = Form(""),
    region: str = Form(""),
    validity: str = Form("有效"),
    importance: str = Form("一般"),
    read_status: str = Form("未读"),
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(400, "文件名不能为空")
    suffix = Path(file.filename).suffix.lower()
    if not suffix:
        raise HTTPException(400, "文件缺少扩展名")
    now = datetime.now()
    rel = Path("uploads") / f"{now:%Y%m}" / f"{uuid.uuid4().hex}{suffix}"
    target = UPLOAD_DIR.parent / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    with open(target, "wb") as out:
        while chunk := file.file.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_UPLOAD_MB * 1024 * 1024:
                out.close()
                target.unlink(missing_ok=True)
                raise HTTPException(413, f"文件超过 {MAX_UPLOAD_MB} MB 限制")
            out.write(chunk)
    try:
        ids = json.loads(domain_ids) if domain_ids else []
    except json.JSONDecodeError:
        ids = []
    pub = datetime.strptime(publish_date, "%Y-%m-%d").date() if publish_date else None
    f = KBFile(
        title=title or Path(file.filename).stem,
        original_name=file.filename,
        storage_path=str(rel).replace("\\", "/"),
        file_type=TYPE_BY_SUFFIX.get(suffix, "其他"),
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=size,
        file_no=file_no, issuer=issuer, publish_date=pub, version=version,
        source_url=source_url, region=region, validity=validity,
        importance=importance, read_status=read_status,
    )
    db.add(f)
    db.flush()
    _sync_domains(db, f, ids)
    db.commit()
    _extract_and_index(db, f)
    return file_to_out(db, f)


@router.post("", status_code=201)
def create_file(payload: FileCreate, db: Session = Depends(get_db)):
    """仅创建元数据（用于外部链接文件或不上传文件的登记）。"""
    f = KBFile(
        title=payload.title, original_name=payload.title, storage_path="",
        file_type=payload.file_type or "其他", file_no=payload.file_no,
        issuer=payload.issuer, publish_date=payload.publish_date, version=payload.version,
        source_url=payload.source_url, region=payload.region, validity=payload.validity,
        importance=payload.importance, read_status=payload.read_status,
    )
    db.add(f)
    db.flush()
    _sync_domains(db, f, payload.domain_ids)
    _sync_notes(db, f, payload.note_ids)
    db.commit()
    index_entity(db, "file", f.id, f.title, f.file_no + " " + f.issuer, f.version)
    db.commit()
    return file_to_out(db, f)


@router.get("/{file_id}")
def get_file(file_id: int, db: Session = Depends(get_db)):
    f = db.query(KBFile).filter(KBFile.id == file_id).first()
    if not f:
        raise HTTPException(404, "文件不存在")
    data = file_to_out(db, f).model_dump()
    data["note_list"] = [{"id": n.id, "title": n.title} for n in f.notes]
    data["case_list"] = [{"id": c.id, "title": c.title} for c in f.cases]
    data["extract_text"] = f.extract.extracted_text[:5000] if f.extract else ""
    return data


@router.put("/{file_id}")
def update_file(file_id: int, payload: FileUpdate, db: Session = Depends(get_db)):
    f = db.query(KBFile).filter(KBFile.id == file_id).first()
    if not f:
        raise HTTPException(404, "文件不存在")
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key in ("domain_ids", "note_ids", "term_ids"):
            continue
        if value is not None:
            setattr(f, key, value)
    if payload.domain_ids is not None:
        _sync_domains(db, f, payload.domain_ids)
    if payload.note_ids is not None:
        _sync_notes(db, f, payload.note_ids)
    f.updated_at = datetime.now()
    remove_entity(db, "file", f.id)
    index_entity(db, "file", f.id, f.title, f.file_no + " " + f.issuer,
                 (f.extract.extracted_text[:200000] if f.extract else ""))
    db.commit()
    return file_to_out(db, f)


@router.post("/{file_id}/rename")
def rename_file(file_id: int, payload: RenameRequest, db: Session = Depends(get_db)):
    f = db.query(KBFile).filter(KBFile.id == file_id).first()
    if not f:
        raise HTTPException(404, "文件不存在")
    old_title = f.title
    f.title = payload.title
    if payload.rename_file and f.storage_path:
        path = _resolve(f.storage_path)
        if path.exists():
            new_name = payload.title[:80].replace("/", "_").replace("\\", "_") + path.suffix
            new_path = path.with_name(new_name)
            path.rename(new_path)
            f.original_name = new_name
            f.storage_path = str(new_path.relative_to(UPLOAD_DIR.parent)).replace("\\", "/")
    f.updated_at = datetime.now()
    remove_entity(db, "file", f.id)
    index_entity(db, "file", f.id, f.title, f.file_no + " " + f.issuer,
                 f.extract.extracted_text[:200000] if f.extract else "")
    db.commit()
    return {"ok": True, "old_title": old_title, "title": f.title}


@router.delete("/{file_id}", status_code=200)
def delete_file(file_id: int, db: Session = Depends(get_db)):
    f = db.query(KBFile).filter(KBFile.id == file_id).first()
    if not f:
        raise HTTPException(404, "文件不存在")
    remove_entity(db, "file", f.id)
    path = _resolve(f.storage_path) if f.storage_path else None
    db.delete(f)
    db.commit()
    if path and path.exists():
        try:
            path.unlink()
        except OSError:
            pass
    return {"ok": True, "deleted_file": file_id}


@router.get("/{file_id}/download")
def download_file(file_id: int, db: Session = Depends(get_db)):
    f = db.query(KBFile).filter(KBFile.id == file_id).first()
    if not f or not f.storage_path:
        raise HTTPException(404, "无实际文件可下载")
    path = _resolve(f.storage_path)
    if not path.exists():
        raise HTTPException(404, "磁盘文件丢失")
    return FileResponse(path, filename=f.original_name, media_type="application/octet-stream")


@router.get("/{file_id}/preview")
def preview_file(file_id: int, db: Session = Depends(get_db)):
    """PDF 在线预览：内联返回 PDF。"""
    f = db.query(KBFile).filter(KBFile.id == file_id).first()
    if not f or not f.storage_path:
        raise HTTPException(404, "无可预览文件")
    path = _resolve(f.storage_path)
    if not path.exists():
        raise HTTPException(404, "磁盘文件丢失")
    return FileResponse(path, media_type="application/pdf",
                        headers={"Content-Disposition": "inline"})


@router.get("/{file_id}/text")
def get_file_text(file_id: int, db: Session = Depends(get_db)):
    f = db.query(KBFile).filter(KBFile.id == file_id).first()
    if not f:
        raise HTTPException(404, "文件不存在")
    ext = f.extract
    return {"file_id": file_id, "text": ext.extracted_text if ext else "",
            "extractor": ext.extractor if ext else "", "pages": ext.page_count if ext else 0}


@router.post("/{file_id}/reextract")
def reextract_file(file_id: int, db: Session = Depends(get_db)):
    f = db.query(KBFile).filter(KBFile.id == file_id).first()
    if not f:
        raise HTTPException(404, "文件不存在")
    _extract_and_index(db, f)
    return {"ok": True, "length": len(f.extract.extracted_text) if f.extract else 0}
