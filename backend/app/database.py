"""数据库引擎、会话与 FTS5 全文索引初始化。"""
from __future__ import annotations

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

from .config import DATABASE_URL

_is_sqlite = DATABASE_URL.startswith("sqlite")

_engine_kwargs = {"pool_pre_ping": True}
if _is_sqlite:
    _engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(DATABASE_URL, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_fts() -> None:
    """创建 FTS5 虚表；优先 trigram（中文子串友好），失败回退 unicode61。"""
    if not _is_sqlite:
        # PostgreSQL 阶段改用 tsvector/pg_trgm，由迁移脚本负责
        return
    with engine.begin() as conn:
        row = conn.execute(text(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='search_index'"
        )).fetchone()
        if row is not None:
            return
        try:
            conn.execute(text("""
                CREATE VIRTUAL TABLE search_index USING fts5(
                    title, body, extra, ref_type UNINDEXED, ref_id UNINDEXED,
                    tokenize='trigram'
                )
            """))
        except Exception:
            conn.execute(text("""
                CREATE VIRTUAL TABLE search_index USING fts5(
                    title, body, extra, ref_type UNINDEXED, ref_id UNINDEXED
                )
            """))
