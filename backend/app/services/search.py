"""FTS5 全文索引维护与检索服务。"""
from __future__ import annotations

import re
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..database import engine, _is_sqlite

TYPE_MAP = {"file": "files", "note": "notes", "term": "terms", "case": "cases"}


def remove_entity(db: Session, ref_type: str, ref_id: int) -> None:
    if not _is_sqlite:
        return
    db.execute(text("DELETE FROM search_index WHERE ref_type=:t AND ref_id=:i"),
               {"t": ref_type, "i": ref_id})


def index_entity(db: Session, ref_type: str, ref_id: int, title: str,
                 body: str = "", extra: str = "") -> None:
    if not _is_sqlite:
        return
    remove_entity(db, ref_type, ref_id)
    db.execute(text(
        "INSERT INTO search_index(title, body, extra, ref_type, ref_id) VALUES(:a,:b,:c,:t,:i)"
    ), {"a": title or "", "b": body or "", "c": extra or "", "t": ref_type, "i": ref_id})


def _match_query(query: str) -> str:
    """把用户输入转成 FTS5 短语查询，过滤特殊字符。"""
    parts = [p for p in re.split(r"[\s，,、；;]+", query.strip()) if p]
    if not parts:
        return '""'
    safe = [re.sub(r'["*\(\):^+\-]', " ", p).strip() for p in parts]
    safe = [p for p in safe if p]
    if not safe:
        return '""'
    return " AND ".join(f'"{p}"' for p in safe)


def search(db: Session, query: str, types: Optional[list[str]] = None,
           limit: int = 50) -> list[dict]:
    if not _is_sqlite:
        return []
    q = _match_query(query)
    sql = text("""
        SELECT ref_type, ref_id,
               snippet(search_index, 1, '<mark>', '</mark>', ' … ', 18) AS snippet,
               bm25(search_index, 10.0, 1.0, 0.5) AS rank
        FROM search_index
        WHERE search_index MATCH :q
        ORDER BY rank
        LIMIT :lim
    """)
    rows = db.execute(sql, {"q": q, "lim": limit * 4}).fetchall()
    results = []
    seen = set()
    for row in rows:
        rtype, rid, snippet, rank = row
        if types and rtype not in types:
            continue
        key = (rtype, rid)
        if key in seen:
            continue
        seen.add(key)
        table = TYPE_MAP.get(rtype)
        if not table:
            continue
        entity = db.execute(text(f"SELECT * FROM {table} WHERE id=:i"), {"i": rid}).fetchone()
        if entity is None:
            continue
        mapping = {
            "file": ("files", "title"), "note": ("notes", "title"),
            "term": ("terms", "term_zh"), "case": ("cases", "title"),
        }
        _, title_col = mapping[rtype]
        ent = dict(entity._mapping)
        results.append({
            "ref_type": rtype,
            "ref_id": rid,
            "title": ent.get(title_col, ""),
            "snippet": snippet,
            "extra": ent.get("term_en") or ent.get("original_name") or "",
            "rank": rank,
        })
        if len(results) >= limit:
            break
    return results


def reindex_all(db: Session) -> dict:
    """从业务表重建全部索引（用于索引损坏或首次升级）。"""
    counts = {k: 0 for k in TYPE_MAP}
    db.execute(text("DELETE FROM search_index"))
    for rtype, table in TYPE_MAP.items():
        rows = db.execute(text(f"SELECT * FROM {table}")).fetchall()
        for row in rows:
            d = dict(row._mapping)
            if rtype == "file":
                body = d.get("file_no", "") + " " + d.get("issuer", "")
                extract = db.execute(text(
                    "SELECT extracted_text FROM file_extracts WHERE file_id=:i"
                ), {"i": d["id"]}).fetchone()
                if extract and extract[0]:
                    body += "\n" + extract[0][:200000]
                index_entity(db, rtype, d["id"], d.get("title", ""), body,
                             " ".join(str(v) for v in (d.get("version"), d.get("region")) if v))
            elif rtype == "note":
                import re as _re
                plain = _re.sub(r"[#*`>\-\[\]()!]", " ", d.get("content_md", ""))
                index_entity(db, rtype, d["id"], d.get("title", ""), plain,
                             d.get("keywords", ""))
            elif rtype == "term":
                idx = " ".join(str(d.get(k, "")) for k in
                               ("term_zh", "term_en", "abbreviation", "definition", "formula"))
                index_entity(db, rtype, d["id"], idx, d.get("definition", ""),
                             d.get("abbreviation", ""))
            else:
                body = " ".join(str(d.get(k, "")) for k in
                                ("objective", "standards_used", "data_sources",
                                 "calculation", "results"))
                index_entity(db, rtype, d["id"], d.get("title", ""), body,
                             d.get("industry", ""))
            counts[rtype] += 1
    db.commit()
    return counts
