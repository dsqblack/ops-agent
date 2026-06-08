"""知识库管理 API"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from knowledge_repo import list_knowledge, count_knowledge, delete_knowledge
from rebuild import rebuild as rebuild_kb

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


@router.get("/list")
def list_kb(doc_type: str = "", limit: int = 50, offset: int = 0, db: Session = Depends(get_db)):
    items = list_knowledge(db, doc_type if doc_type else None, limit, offset)
    total = count_knowledge(db)
    return {"total": total, "items": items}


@router.get("/count")
def kb_count(db: Session = Depends(get_db)):
    return {"total": count_knowledge(db)}


@router.delete("/{kb_id}")
def delete_kb(kb_id: int, db: Session = Depends(get_db)):
    ok = delete_knowledge(db, kb_id)
    return {"success": ok}


@router.post("/rebuild")
def rebuild(full_reset: bool = True):
    """重新解析 MD 文档 → 清空 MySQL → 重建向量库"""
    result = rebuild_kb(full_reset=full_reset)
    return result
