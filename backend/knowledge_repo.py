"""MySQL 知识库 CRUD"""
import time
from sqlalchemy import text
from sqlalchemy.orm import Session
from typing import Optional
from logger import logger as log

TABLE = "ops_knowledge"


def insert_knowledge(
    db: Session,
    doc_type: str, category: str, title: str,
    symptoms: str = "", causes: str = "", solutions: str = "",
    tags: str = "", module_code: str = "", action_code: str = "",
    service_code: str = "", extra: str = "",
) -> int:
    sql = text(f"""
        INSERT INTO {TABLE}
        (doc_type, category, title, symptoms, causes, solutions,
         tags, module_code, action_code, service_code, extra)
        VALUES (:doc_type, :category, :title, :symptoms, :causes, :solutions,
                :tags, :module_code, :action_code, :service_code, :extra)
    """)
    result = db.execute(sql, {
        "doc_type": doc_type, "category": category, "title": title,
        "symptoms": symptoms, "causes": causes, "solutions": solutions,
        "tags": tags, "module_code": module_code, "action_code": action_code,
        "service_code": service_code, "extra": extra,
    })
    db.commit()
    return result.lastrowid


def search_knowledge_fts(db: Session, query: str, limit: int = 10) -> list[dict]:
    t0 = time.time()
    sql = text(f"""
        SELECT * FROM {TABLE}
        WHERE title LIKE :q OR symptoms LIKE :q OR causes LIKE :q OR tags LIKE :q
        ORDER BY
            CASE
                WHEN title LIKE :q2 THEN 0
                WHEN symptoms LIKE :q2 THEN 1
                ELSE 2
            END,
            id DESC
        LIMIT :lim
    """)
    like_q = f"%{query}%"
    rows = db.execute(sql, {"q": like_q, "q2": like_q, "lim": limit}).fetchall()
    result = [dict(row._mapping) for row in rows]
    log.debug(f"[DB] FTS: \"{query[:60]}\" → {len(result)} 条, {time.time()-t0:.3f}s")
    return result


def list_knowledge(db: Session, doc_type: Optional[str] = None, limit: int = 50, offset: int = 0) -> list[dict]:
    if doc_type:
        rows = db.execute(
            text(f"SELECT * FROM {TABLE} WHERE doc_type=:dt ORDER BY id DESC LIMIT :lim OFFSET :off"),
            {"dt": doc_type, "lim": limit, "off": offset}
        ).fetchall()
    else:
        rows = db.execute(
            text(f"SELECT * FROM {TABLE} ORDER BY id DESC LIMIT :lim OFFSET :off"),
            {"lim": limit, "off": offset}
        ).fetchall()
    return [dict(row._mapping) for row in rows]


def count_knowledge(db: Session) -> int:
    row = db.execute(text(f"SELECT COUNT(*) as cnt FROM {TABLE}")).fetchone()
    return row._mapping["cnt"]


def delete_knowledge(db: Session, kb_id: int) -> bool:
    result = db.execute(text(f"DELETE FROM {TABLE} WHERE id=:id"), {"id": kb_id})
    db.commit()
    return result.rowcount > 0
