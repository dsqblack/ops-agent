"""FastAPI 入口"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager

from chat_router import router as chat_router
from knowledge_router import router as knowledge_router
from rag_pipeline import init_vector_store


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时加载向量库
    init_vector_store()
    yield


app = FastAPI(title="运维智能问答 Agent", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(chat_router)
app.include_router(knowledge_router)

# 文档下载目录
doc_dir = os.path.join(os.path.dirname(__file__), "..", "backend", "doc")
if os.path.exists(doc_dir):
    app.mount("/api/doc", StaticFiles(directory=doc_dir), name="docs")

frontend_dir = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.exists(frontend_dir):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")


@app.get("/api/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8082)
