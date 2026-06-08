"""Pydantic 数据模型"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel


# ─── 知识库模型 ───
class KnowledgeItem(BaseModel):
    id: Optional[int] = None
    doc_type: str = ""
    category: str = ""
    title: str = ""
    symptoms: str = ""
    causes: str = ""
    solutions: str = ""
    tags: str = ""
    module_code: str = ""
    action_code: str = ""
    service_code: str = ""
    extra: str = ""
    created_at: Optional[str] = None


# ─── 对话模型 ───
class ChatMessage(BaseModel):
    role: str  # user / assistant
    content: str


class ChatRequest(BaseModel):
    question: str
    history: list[ChatMessage] = []


class CauseItem(BaseModel):
    rank: int
    cause: str
    confidence: str = "medium"


class StepItem(BaseModel):
    step: int
    description: str


class SolutionItem(BaseModel):
    cause: str
    action: str


class ChatResponse(BaseModel):
    answer: str
    possible_causes: list[CauseItem] = []
    diagnosis_steps: list[StepItem] = []
    solutions: list[SolutionItem] = []
    references: list[str] = []
    raw_answer: str = ""
