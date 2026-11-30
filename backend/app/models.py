"""SQLAlchemy ORM 模型：全部业务表与关联表（阶段 2）。"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, Table, Text,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

# ------------------------------ 关联表 ------------------------------

file_domains = Table(
    "file_domains", Base.metadata,
    Column("file_id", Integer, ForeignKey("files.id", ondelete="CASCADE"), primary_key=True),
    Column("domain_id", Integer, ForeignKey("domains.id", ondelete="CASCADE"), primary_key=True),
)

note_domains = Table(
    "note_domains", Base.metadata,
    Column("note_id", Integer, ForeignKey("notes.id", ondelete="CASCADE"), primary_key=True),
    Column("domain_id", Integer, ForeignKey("domains.id", ondelete="CASCADE"), primary_key=True),
)

case_domains = Table(
    "case_domains", Base.metadata,
    Column("case_id", Integer, ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True),
    Column("domain_id", Integer, ForeignKey("domains.id", ondelete="CASCADE"), primary_key=True),
)

task_domains = Table(
    "task_domains", Base.metadata,
    Column("task_id", Integer, ForeignKey("learning_tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("domain_id", Integer, ForeignKey("domains.id", ondelete="CASCADE"), primary_key=True),
)

note_files = Table(
    "note_files", Base.metadata,
    Column("note_id", Integer, ForeignKey("notes.id", ondelete="CASCADE"), primary_key=True),
    Column("file_id", Integer, ForeignKey("files.id", ondelete="CASCADE"), primary_key=True),
)

note_terms = Table(
    "note_terms", Base.metadata,
    Column("note_id", Integer, ForeignKey("notes.id", ondelete="CASCADE"), primary_key=True),
    Column("term_id", Integer, ForeignKey("terms.id", ondelete="CASCADE"), primary_key=True),
)

note_cases = Table(
    "note_cases", Base.metadata,
    Column("note_id", Integer, ForeignKey("notes.id", ondelete="CASCADE"), primary_key=True),
    Column("case_id", Integer, ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True),
)

note_links = Table(
    "note_links", Base.metadata,
    Column("source_id", Integer, ForeignKey("notes.id", ondelete="CASCADE"), primary_key=True),
    Column("target_id", Integer, ForeignKey("notes.id", ondelete="CASCADE"), primary_key=True),
)

case_files = Table(
    "case_files", Base.metadata,
    Column("case_id", Integer, ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True),
    Column("file_id", Integer, ForeignKey("files.id", ondelete="CASCADE"), primary_key=True),
)

case_terms = Table(
    "case_terms", Base.metadata,
    Column("case_id", Integer, ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True),
    Column("term_id", Integer, ForeignKey("terms.id", ondelete="CASCADE"), primary_key=True),
)

task_notes = Table(
    "task_notes", Base.metadata,
    Column("task_id", Integer, ForeignKey("learning_tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("note_id", Integer, ForeignKey("notes.id", ondelete="CASCADE"), primary_key=True),
)

term_relations = Table(
    "term_relations", Base.metadata,
    Column("term_id", Integer, ForeignKey("terms.id", ondelete="CASCADE"), primary_key=True),
    Column("related_id", Integer, ForeignKey("terms.id", ondelete="CASCADE"), primary_key=True),
)


# ------------------------------ 业务表 ------------------------------

class Domain(Base):
    """专业领域（自关联，支持多级分类）"""
    __tablename__ = "domains"
    id = Column(Integer, primary_key=True, autoincrement=True)
    parent_id = Column(Integer, ForeignKey("domains.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(Text, nullable=False)
    icon = Column(Text, default="📁")
    description = Column(Text, default="")
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now)

    # parent 为多对一（remote_side 指向父表 id），children 由 backref 生成一对多列表
    parent = relationship("Domain", backref="children", remote_side=[id])
    files = relationship("KBFile", secondary=file_domains, back_populates="domains")
    notes = relationship("Note", secondary=note_domains, back_populates="domains")
    cases = relationship("CaseStudy", secondary=case_domains, back_populates="domains")
    terms = relationship("Term", back_populates="domain")


class KBFile(Base):
    """文件元数据；真实文件存于 data/uploads/<year>/<uuid>.<ext>"""
    __tablename__ = "files"
    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(Text, nullable=False, index=True)
    original_name = Column(Text, nullable=False)
    storage_path = Column(Text, nullable=False, unique=True)
    file_type = Column(Text, default="其他")
    mime_type = Column(Text, default="application/octet-stream")
    size_bytes = Column(Integer, default=0)
    file_no = Column(Text, default="", index=True)          # 文件编号/标准编号
    issuer = Column(Text, default="")                       # 发布机构
    publish_date = Column(Date, nullable=True)
    version = Column(Text, default="")                      # 版本号（同标准多版本）
    source_url = Column(Text, default="")
    region = Column(Text, default="")                        # 适用地区
    validity = Column(Text, default="有效")                  # 有效性：有效/废止/待确认
    importance = Column(Text, default="一般")                # 重要程度
    read_status = Column(Text, default="未读")               # 阅读状态
    uploaded_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    domains = relationship("Domain", secondary=file_domains, back_populates="files")
    extract = relationship("FileExtract", back_populates="file", uselist=False, cascade="all, delete-orphan")
    notes = relationship("Note", secondary=note_files, back_populates="files")
    cases = relationship("CaseStudy", secondary=case_files, back_populates="files")
    attachments = relationship("Attachment", back_populates="file", cascade="all, delete-orphan")


class FileExtract(Base):
    """文件正文提取结果（PDF/Word/PPT/Excel）"""
    __tablename__ = "file_extracts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    file_id = Column(Integer, ForeignKey("files.id", ondelete="CASCADE"), unique=True, index=True)
    extracted_text = Column(Text, default="")
    extractor = Column(Text, default="")
    page_count = Column(Integer, default=0)
    extracted_at = Column(DateTime, default=datetime.now)
    file = relationship("KBFile", back_populates="extract")


class Note(Base):
    """笔记（Markdown 正文）"""
    __tablename__ = "notes"
    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(Text, nullable=False, index=True)
    content_md = Column(Text, default="")
    note_type = Column(Text, default="知识笔记")
    keywords = Column(Text, default="")
    understanding = Column(Text, default="未评估")            # 理解程度
    review_date = Column(Date, nullable=True, index=True)    # 复习日期
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    domains = relationship("Domain", secondary=note_domains, back_populates="notes")
    files = relationship("KBFile", secondary=note_files, back_populates="notes")
    terms = relationship("Term", secondary=note_terms, back_populates="notes")
    cases = relationship("CaseStudy", secondary=note_cases, back_populates="notes")
    linked_notes = relationship(
        "Note", secondary=note_links,
        primaryjoin=id == note_links.c.source_id,
        secondaryjoin=id == note_links.c.target_id,
    )
    review_logs = relationship("ReviewLog", back_populates="note", cascade="all, delete-orphan")


class CaseStudy(Base):
    """案例研究"""
    __tablename__ = "cases"
    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(Text, nullable=False, index=True)
    objective = Column(Text, default="")
    industry = Column(Text, default="")
    standards_used = Column(Text, default="")
    data_sources = Column(Text, default="")
    calculation = Column(Text, default="")
    results = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    domains = relationship("Domain", secondary=case_domains, back_populates="cases")
    files = relationship("KBFile", secondary=case_files, back_populates="cases")
    terms = relationship("Term", secondary=case_terms, back_populates="cases")
    notes = relationship("Note", secondary=note_cases, back_populates="cases")
    attachments = relationship("Attachment", back_populates="case", cascade="all, delete-orphan")


class Term(Base):
    """专业术语与指标"""
    __tablename__ = "terms"
    id = Column(Integer, primary_key=True, autoincrement=True)
    term_zh = Column(Text, nullable=False, index=True)
    term_en = Column(Text, default="", index=True)
    abbreviation = Column(Text, default="", index=True)
    category = Column(Text, default="术语")
    definition = Column(Text, default="")
    formula = Column(Text, default="")
    unit = Column(Text, default="")
    domain_id = Column(Integer, ForeignKey("domains.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    domain = relationship("Domain", back_populates="terms")
    notes = relationship("Note", secondary=note_terms, back_populates="terms")
    cases = relationship("CaseStudy", secondary=case_terms, back_populates="terms")
    related = relationship(
        "Term", secondary=term_relations,
        primaryjoin=id == term_relations.c.term_id,
        secondaryjoin=id == term_relations.c.related_id,
    )


class LearningPath(Base):
    """学习路线"""
    __tablename__ = "learning_paths"
    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(Text, nullable=False)
    description = Column(Text, default="")
    status = Column(Text, default="进行中")
    created_at = Column(DateTime, default=datetime.now)
    stages = relationship("LearningStage", back_populates="path", cascade="all, delete-orphan",
                          order_by="LearningStage.sort_order")


class LearningStage(Base):
    """学习阶段"""
    __tablename__ = "learning_stages"
    id = Column(Integer, primary_key=True, autoincrement=True)
    path_id = Column(Integer, ForeignKey("learning_paths.id", ondelete="CASCADE"), index=True)
    title = Column(Text, nullable=False)
    sort_order = Column(Integer, default=0)
    path = relationship("LearningPath", back_populates="stages")
    tasks = relationship("LearningTask", back_populates="stage", cascade="all, delete-orphan",
                         order_by="LearningTask.planned_start")


class LearningTask(Base):
    """学习任务"""
    __tablename__ = "learning_tasks"
    id = Column(Integer, primary_key=True, autoincrement=True)
    stage_id = Column(Integer, ForeignKey("learning_stages.id", ondelete="CASCADE"), index=True)
    title = Column(Text, nullable=False, index=True)
    planned_start = Column(Date, nullable=True)
    planned_end = Column(Date, nullable=True)
    actual_end = Column(Date, nullable=True)
    est_hours = Column(Float, default=0)
    actual_hours = Column(Float, default=0)
    progress = Column(Integer, default=0)
    mastery = Column(Text, default="未掌握")
    outcome = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)
    stage = relationship("LearningStage", back_populates="tasks")
    domains = relationship("Domain", secondary=task_domains, back_populates=None)
    notes = relationship("Note", secondary=task_notes, back_populates=None)


class Attachment(Base):
    """成果附件：关联到某个案例的附加文件（真实文件仍存于 files 表）"""
    __tablename__ = "attachments"
    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(Integer, ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    file_id = Column(Integer, ForeignKey("files.id", ondelete="CASCADE"), index=True)
    label = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)
    file = relationship("KBFile", back_populates="attachments")
    case = relationship("CaseStudy", back_populates="attachments")


class ReviewLog(Base):
    """复习记录"""
    __tablename__ = "review_logs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    note_id = Column(Integer, ForeignKey("notes.id", ondelete="CASCADE"), index=True)
    reviewed_at = Column(DateTime, default=datetime.now)
    result = Column(Text, default="已复习")
    next_review_date = Column(Date, nullable=True)
    note = relationship("Note", back_populates="review_logs")


class Setting(Base):
    """系统设置（键值表，便于扩展与迁移）"""
    __tablename__ = "settings"
    key = Column(Text, primary_key=True)
    value = Column(Text, default="")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
