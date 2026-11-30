"""Pydantic v2 数据校验模型。"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------- 专业领域 ----------------
class DomainBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    parent_id: Optional[int] = None
    icon: str = "📁"
    description: str = ""
    sort_order: int = 0


class DomainCreate(DomainBase):
    pass


class DomainUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    parent_id: Optional[int] = None
    icon: Optional[str] = None
    description: Optional[str] = None
    sort_order: Optional[int] = None


class DomainOut(ORMBase, DomainBase):
    id: int
    created_at: datetime
    children: list["DomainOut"] = []


DomainOut.model_rebuild()


# ---------------- 文件 ----------------
class FileBase(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    file_no: str = ""
    domain_ids: list[int] = []
    issuer: str = ""
    publish_date: Optional[date] = None
    version: str = ""
    source_url: str = ""
    region: str = ""
    validity: str = "有效"
    importance: str = "一般"
    read_status: str = "未读"
    file_type: Optional[str] = None
    note_ids: list[int] = []
    term_ids: list[int] = []


class FileCreate(FileBase):
    pass


class FileUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    file_no: Optional[str] = None
    domain_ids: Optional[list[int]] = None
    issuer: Optional[str] = None
    publish_date: Optional[date] = None
    version: Optional[str] = None
    source_url: Optional[str] = None
    region: Optional[str] = None
    validity: Optional[str] = None
    importance: Optional[str] = None
    read_status: Optional[str] = None
    note_ids: Optional[list[int]] = None
    term_ids: Optional[list[int]] = None


class FileOut(ORMBase):
    id: int
    title: str
    original_name: str
    storage_path: str
    file_type: str
    mime_type: str
    size_bytes: int
    file_no: str
    issuer: str
    publish_date: Optional[date]
    version: str
    source_url: str
    region: str
    validity: str
    importance: str
    read_status: str
    uploaded_at: datetime
    updated_at: datetime
    domains: list[DomainOut] = []
    extract_status: str = "无正文"
    extract_length: int = 0


# ---------------- 笔记 ----------------
class NoteBase(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    content_md: str = ""
    note_type: str = "知识笔记"
    keywords: str = ""
    understanding: str = "未评估"
    review_date: Optional[date] = None
    domain_ids: list[int] = []
    file_ids: list[int] = []
    term_ids: list[int] = []
    case_ids: list[int] = []
    linked_note_ids: list[int] = []


class NoteCreate(NoteBase):
    pass


class NoteUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    content_md: Optional[str] = None
    note_type: Optional[str] = None
    keywords: Optional[str] = None
    understanding: Optional[str] = None
    review_date: Optional[date] = None
    domain_ids: Optional[list[int]] = None
    file_ids: Optional[list[int]] = None
    term_ids: Optional[list[int]] = None
    case_ids: Optional[list[int]] = None
    linked_note_ids: Optional[list[int]] = None


class NoteOut(ORMBase):
    id: int
    title: str
    content_md: str
    note_type: str
    keywords: str
    understanding: str
    review_date: Optional[date]
    created_at: datetime
    updated_at: datetime
    domains: list[DomainOut] = []


class NoteDetailOut(NoteOut):
    files: list[FileOut] = []
    terms: list["TermOut"] = []
    cases: list["CaseOut"] = []
    linked_notes: list[NoteOut] = []


# ---------------- 术语 ----------------
class TermBase(BaseModel):
    term_zh: str = Field(min_length=1, max_length=200)
    term_en: str = ""
    abbreviation: str = ""
    category: str = "术语"
    definition: str = ""
    formula: str = ""
    unit: str = ""
    domain_id: Optional[int] = None
    related_ids: list[int] = []


class TermCreate(TermBase):
    pass


class TermUpdate(BaseModel):
    term_zh: Optional[str] = Field(default=None, min_length=1, max_length=200)
    term_en: Optional[str] = None
    abbreviation: Optional[str] = None
    category: Optional[str] = None
    definition: Optional[str] = None
    formula: Optional[str] = None
    unit: Optional[str] = None
    domain_id: Optional[int] = None
    related_ids: Optional[list[int]] = None


class TermOut(ORMBase, TermBase):
    id: int
    created_at: datetime


# ---------------- 案例 ----------------
class CaseBase(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    objective: str = ""
    industry: str = ""
    standards_used: str = ""
    data_sources: str = ""
    calculation: str = ""
    results: str = ""
    domain_ids: list[int] = []
    file_ids: list[int] = []
    term_ids: list[int] = []
    note_ids: list[int] = []
    attachment_file_ids: list[int] = []


class CaseCreate(CaseBase):
    pass


class CaseUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    objective: Optional[str] = None
    industry: Optional[str] = None
    standards_used: Optional[str] = None
    data_sources: Optional[str] = None
    calculation: Optional[str] = None
    results: Optional[str] = None
    domain_ids: Optional[list[int]] = None
    file_ids: Optional[list[int]] = None
    term_ids: Optional[list[int]] = None
    note_ids: Optional[list[int]] = None
    attachment_file_ids: Optional[list[int]] = None


class CaseOut(ORMBase):
    id: int
    title: str
    objective: str
    industry: str
    standards_used: str
    data_sources: str
    calculation: str
    results: str
    created_at: datetime
    updated_at: datetime
    domains: list[DomainOut] = []


class CaseDetailOut(CaseOut):
    files: list[FileOut] = []
    terms: list[TermOut] = []
    notes: list[NoteOut] = []
    attachments: list[FileOut] = []


# ---------------- 学习 ----------------
class PathCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    status: str = "进行中"


class PathUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None


class StageCreate(BaseModel):
    path_id: int
    title: str = Field(min_length=1, max_length=200)
    sort_order: int = 0


class StageUpdate(BaseModel):
    title: Optional[str] = None
    sort_order: Optional[int] = None


class TaskBase(BaseModel):
    stage_id: int
    title: str = Field(min_length=1, max_length=300)
    planned_start: Optional[date] = None
    planned_end: Optional[date] = None
    actual_end: Optional[date] = None
    est_hours: float = 0
    actual_hours: float = 0
    progress: int = Field(default=0, ge=0, le=100)
    mastery: str = "未掌握"
    outcome: str = ""
    domain_ids: list[int] = []
    note_ids: list[int] = []


class TaskCreate(TaskBase):
    pass


class TaskUpdate(BaseModel):
    stage_id: Optional[int] = None
    title: Optional[str] = None
    planned_start: Optional[date] = None
    planned_end: Optional[date] = None
    actual_end: Optional[date] = None
    est_hours: Optional[float] = None
    actual_hours: Optional[float] = None
    progress: Optional[int] = Field(default=None, ge=0, le=100)
    mastery: Optional[str] = None
    outcome: Optional[str] = None
    domain_ids: Optional[list[int]] = None
    note_ids: Optional[list[int]] = None


class TaskOut(ORMBase):
    id: int
    stage_id: int
    title: str
    planned_start: Optional[date]
    planned_end: Optional[date]
    actual_end: Optional[date]
    est_hours: float
    actual_hours: float
    progress: int
    mastery: str
    outcome: str
    domains: list[DomainOut] = []


class StageOut(ORMBase):
    id: int
    path_id: int
    title: str
    sort_order: int
    tasks: list[TaskOut] = []


class PathOut(ORMBase):
    id: int
    title: str
    description: str
    status: str
    stages: list[StageOut] = []


class ReviewCreate(BaseModel):
    result: str = "已复习"
    next_review_date: Optional[date] = None


# ---------------- 搜索 / 系统 ----------------
class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    types: list[str] = []
    domain_id: Optional[int] = None
    limit: int = Field(default=50, ge=1, le=200)


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    rename_file: bool = False


class SettingUpdate(BaseModel):
    value: str
