"""RAG 管道：MySQL + InMemoryVectorStore 双路检索 + DeepSeek"""
import re, time
from sqlalchemy.orm import Session
from sqlalchemy import text
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_community.embeddings import FastEmbedEmbeddings
from config import DEEPSEEK_API_KEY, DEEPSEEK_MODEL, DEEPSEEK_BASE_URL
from database import get_db
from knowledge_repo import search_knowledge_fts
from prompts import SYSTEM_PROMPT, QA_TEMPLATE
from logger import logger as log

_vector_store: InMemoryVectorStore = None

def init_vector_store():
    """启动时调用：尝试加载向量库，失败则降级为 MySQL-only"""
    global _vector_store
    log.info("[Init] 初始化 FastEmbed (BAAI/bge-small-zh-v1.5)...")
    try:
        t0 = time.time()
        embeddings = FastEmbedEmbeddings(model_name="BAAI/bge-small-zh-v1.5")
        _vector_store = InMemoryVectorStore(embeddings)

        db = next(get_db())
        try:
            rows = db.execute(text("SELECT * FROM ops_knowledge")).fetchall()
            items, metas = [], []
            for row in rows:
                item = dict(row._mapping)
                title = item.get("title", "")
                symptoms = (item.get("symptoms") or "")[:300]
                causes = (item.get("causes") or "")[:300]
                solutions = (item.get("solutions") or "")[:300]
                content = f"{title}\n{symptoms}\n{causes}\n{solutions}"
                items.append(content)
                metas.append({
                    "id": item["id"],
                    "title": title,
                    "doc_type": item.get("doc_type", ""),
                    "category": item.get("category", ""),
                })
            _vector_store.add_texts(items, metadatas=metas)
            log.info(f"[Init] ✓ 向量库加载完成 — {len(items)} 条, 耗时 {time.time()-t0:.1f}s")
        finally:
            db.close()
    except Exception as e:
        _vector_store = None
        log.warning(f"[Init] ⚠ 向量模型下载失败（网络问题），降级为 MySQL 全文检索: {e}")
        log.warning("[Init] 启动后仍可正常使用，只是少了语义搜索功能")


def _vector_search(question: str, k: int = 5) -> list[dict]:
    if _vector_store is None:
        return []
    docs = _vector_store.similarity_search_with_score(question, k=k)
    results = []
    for doc, score in docs:
        results.append({
            "id": doc.metadata.get("id", 0),
            "title": doc.metadata.get("title", ""),
            "doc_type": doc.metadata.get("doc_type", ""),
            "category": doc.metadata.get("category", ""),
            "score": float(score),
        })
    return results


def _build_context(kb_items: list[dict]) -> str:
    parts = []
    for i, item in enumerate(kb_items, 1):
        title = item.get("title", "")
        causes = (item.get("causes") or "")[:300]
        symptoms = (item.get("symptoms") or "")[:200]
        solutions = (item.get("solutions") or "")[:300]
        parts.append(f"【参考 {i}】{title}\n  异常: {symptoms}\n  原因: {causes}\n  方案: {solutions}")
    return "\n---\n".join(parts)


class OpsRAGPipeline:
    def __init__(self):
        self.llm = self._init_llm()

    def _init_llm(self):
        if not DEEPSEEK_API_KEY or DEEPSEEK_API_KEY.startswith("sk-your"):
            return None
        return ChatOpenAI(
            model=DEEPSEEK_MODEL,
            openai_api_key=DEEPSEEK_API_KEY,
            openai_api_base=DEEPSEEK_BASE_URL,
            temperature=0.3,
            max_tokens=2048,
        )

    def search(self, question: str, db: Session, top_k: int = 8) -> list[dict]:
        seen = set()
        results = []

        # 1. MySQL 全文检索
        t0 = time.time()
        fts_items = search_knowledge_fts(db, question, limit=top_k)
        log.info(f"[DB] MySQL LIKE 检索: 匹配 {len(fts_items)} 条, 耗时 {time.time()-t0:.3f}s")
        for item in fts_items:
            if item["id"] not in seen:
                seen.add(item["id"])
                results.append(item)
                log.debug(f"[DB]   → #{item['id']} {item.get('title','')[:60]}")

        # 2. 内存向量检索
        t1 = time.time()
        vec_docs = _vector_search(question)
        log.info(f"[Vector] 向量相似度检索: 匹配 {len(vec_docs)} 条, 耗时 {time.time()-t1:.3f}s")
        for doc in vec_docs:
            kid = doc["id"]
            if kid and kid not in seen:
                seen.add(kid)
                row = db.execute(text("SELECT * FROM ops_knowledge WHERE id=:id"), {"id": kid}).fetchone()
                if row:
                    results.append(dict(row._mapping))
                    log.debug(f"[Vector]   → #{kid} {doc['title'][:60]} (score={doc['score']:.3f})")

        log.info(f"[Retriever] 合并去重后: {len(results)} 条")
        return results[:top_k]

    def ask(self, question: str, history: list = None) -> dict:
        if not self.llm:
            log.warning("[LLM] 未配置 API Key，返回降级响应")
            return fallback("LLM 未配置，在 backend/.env 填入 DEEPSEEK_API_KEY")

        log.info(f"═══════════ 新问答 ═══════════")
        log.info(f"[User] {question[:200]}")

        db = next(get_db())
        try:
            items = self.search(question, db)
        finally:
            db.close()

        if not items:
            log.warning("[Retriever] ❌ 知识库无匹配")
            return fallback("知识库中未匹配到相关资料，试试换个关键词")

        context = _build_context(items)
        refs = [item.get("title", f"#{item['id']}") for item in items[:3]]
        prompt = QA_TEMPLATE.format(context=context, question=question)

        log.info(f"[Context] 拼接 {len(items)} 条知识, 共 {len(context)} 字符")
        log.debug(f"[Context] ---\n{context[:800]}...\n---")

        messages = [SystemMessage(content=SYSTEM_PROMPT)]
        if history:
            for msg in history[-4:]:
                r, c = msg.get("role", ""), msg.get("content", "")
                messages.append(HumanMessage(content=c) if r == "user" else AIMessage(content=c))
        messages.append(HumanMessage(content=prompt))

        log.info(f"[LLM] 发送请求 (DeepSeek {DEEPSEEK_MODEL}, history={len(history or [])}轮)...")
        t0 = time.time()
        try:
            resp = self.llm.invoke(messages)
            answer = resp.content if hasattr(resp, "content") else str(resp)
            cost = time.time() - t0
            log.info(f"[LLM] ✓ 返回完成, 耗时 {cost:.1f}s, {len(answer)} 字符")

            result = parse_response(answer, refs)
            cause_text = "、".join(c["cause"][:30] for c in result["possible_causes"][:3])
            log.info(f"[Response] 🎯 原因: {cause_text or '(无)'}")
            log.info(f"[Response] 🔧 排查: {len(result['diagnosis_steps'])} 步")
            log.info(f"[Response] ✅ 方案: {len(result['solutions'])} 条")
            log.info(f"[Response] 📎 参考: {', '.join(refs)}")
            return result
        except Exception as e:
            cost = time.time() - t0
            log.error(f"[LLM] ❌ 调用失败 (耗时 {cost:.1f}s): {e}")
            return fallback(f"LLM 调用失败: {e}")


def parse_response(answer: str, refs: list[str]) -> dict:
    r = {"answer": answer, "possible_causes": [], "diagnosis_steps": [], "solutions": [], "references": refs, "raw_answer": answer}
    sec = None
    for line in answer.split("\n"):
        s = line.strip()
        if not s: continue
        if "🎯" in s or "可能原因" in s: sec = "c"; continue
        if "🔧" in s or "排查" in s: sec = "d"; continue
        if "✅" in s or "解决" in s: sec = "s"; continue
        if "📎" in s or "参考" in s: sec = None; continue
        m = re.match(r"\d+[\.\)、]\s*(.*)", s)
        if not m: continue
        if sec == "c":
            r["possible_causes"].append({"rank": len(r["possible_causes"])+1, "cause": m.group(1), "confidence": "medium"})
        elif sec == "d":
            r["diagnosis_steps"].append({"step": len(r["diagnosis_steps"])+1, "description": m.group(1)})
        elif sec == "s":
            r["solutions"].append({"cause": f"方案{len(r['solutions'])+1}", "action": m.group(1)})
    return r


def fallback(msg: str) -> dict:
    return {"answer": msg, "possible_causes": [], "diagnosis_steps": [], "solutions": [], "references": [], "raw_answer": msg}
