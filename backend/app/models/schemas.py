"""
Pydantic models for request/response validation.
"""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ── Document schemas ────────────────────────────────────────────────

class DocumentStatus(str, Enum):
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class UploadResponse(BaseModel):
    document_id: str
    filename: str
    status: DocumentStatus
    message: str


class DocumentInfo(BaseModel):
    document_id: str
    filename: str
    status: DocumentStatus
    chunk_count: int | None = None
    error_message: str | None = None
    uploaded_at: datetime


class DocumentListResponse(BaseModel):
    documents: list[DocumentInfo]


# ── Chat schemas ─────────────────────────────────────────────────────

class ChatMessage(BaseModel):
    """A single message in the conversation history."""
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1)


class ChatRequest(BaseModel):
    """
    Body for POST /chat.

    document_id is optional - if omitted, the chatbot searches across
    all uploaded documents. If provided, it scopes retrieval to that
    document only.
    """
    question: str = Field(..., min_length=1, max_length=2000)
    document_id: str | None = None
    chat_history: list[ChatMessage] = Field(default_factory=list)


class SourceChunk(BaseModel):
    """A retrieved source chunk shown alongside the LLM answer."""
    filename: str
    page: int | str
    chunk_index: int
    preview: str


class ChatResponse(BaseModel):
    """
    Used only for the /chat/sources endpoint (non-streaming).
    The main /chat endpoint streams plain text.
    """
    sources: list[SourceChunk]