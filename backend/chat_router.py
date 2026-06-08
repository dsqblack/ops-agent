"""对话 API"""
import time
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from models import ChatRequest, ChatResponse, CauseItem, StepItem, SolutionItem
from rag_pipeline import OpsRAGPipeline
from logger import logger as log

router = APIRouter(prefix="/api", tags=["chat"])

pipeline: OpsRAGPipeline | None = None


def get_pipeline() -> OpsRAGPipeline:
    global pipeline
    if pipeline is None:
        pipeline = OpsRAGPipeline()
    return pipeline


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest, db: Session = Depends(get_db)):
    t0 = time.time()
    log.info(f"[API] POST /api/chat | question=\"{req.question[:100]}\" | history={len(req.history)}轮")

    pipe = get_pipeline()
    history_dicts = [{"role": m.role, "content": m.content} for m in req.history]
    result = pipe.ask(req.question, history_dicts)

    total = time.time() - t0
    log.info(f"[API] ✓ 响应完成, 总耗时 {total:.1f}s")

    return ChatResponse(
        answer=result.get("answer", ""),
        possible_causes=[CauseItem(**c) for c in result.get("possible_causes", [])],
        diagnosis_steps=[StepItem(**s) for s in result.get("diagnosis_steps", [])],
        solutions=[SolutionItem(**sol) for sol in result.get("solutions", [])],
        references=result.get("references", []),
        raw_answer=result.get("raw_answer", ""),
    )


@router.post("/chat/search")
def search_knowledge(req: ChatRequest, db: Session = Depends(get_db)):
    t0 = time.time()
    log.info(f"[API] POST /api/chat/search | \"{req.question[:100]}\"")

    pipe = get_pipeline()
    items = pipe.search(req.question, db)

    log.info(f"[API] ✓ 检索完成, {len(items)} 条, 耗时 {time.time()-t0:.1f}s")
    return {
        "total": len(items),
        "items": [{
            "id": item.get("id"), "title": item.get("title"),
            "doc_type": item.get("doc_type"), "category": item.get("category"),
            "symptoms": (item.get("symptoms") or "")[:200],
            "causes": (item.get("causes") or "")[:200],
            "solutions": (item.get("solutions") or "")[:200],
        } for item in items],
    }
