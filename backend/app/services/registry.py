"""
In-memory document registry.

Tracks the processing status and metadata of each uploaded document.
This is intentionally simple (a dict in process memory) because this
is a single-user, single-process local application. If this were
extended to multiple users or needed to survive restarts, this would
become a small SQLite table instead - the interface below is written
so that swap would only touch this file.
"""

import logging
import threading
from datetime import datetime, timezone

from app.models.schemas import DocumentInfo, DocumentStatus

logger = logging.getLogger(__name__)

# Protects access to _documents from concurrent requests.
_lock = threading.Lock()
_documents: dict[str, DocumentInfo] = {}


def create_document(document_id: str, filename: str) -> DocumentInfo:
    """Register a new document as 'processing'."""
    info = DocumentInfo(
        document_id=document_id,
        filename=filename,
        status=DocumentStatus.PROCESSING,
        uploaded_at=datetime.now(timezone.utc),
    )
    with _lock:
        _documents[document_id] = info
    logger.info("Registered document %s (%s) as processing", document_id, filename)
    return info


def mark_ready(document_id: str, chunk_count: int) -> None:
    """Mark a document as successfully processed."""
    with _lock:
        if document_id in _documents:
            _documents[document_id].status = DocumentStatus.READY
            _documents[document_id].chunk_count = chunk_count
    logger.info("Document %s marked ready (%d chunks)", document_id, chunk_count)


def mark_failed(document_id: str, error_message: str) -> None:
    """Mark a document as failed, recording the error for display."""
    with _lock:
        if document_id in _documents:
            _documents[document_id].status = DocumentStatus.FAILED
            _documents[document_id].error_message = error_message
    logger.error("Document %s marked failed: %s", document_id, error_message)


def get_document(document_id: str) -> DocumentInfo | None:
    """Retrieve a single document's info, or None if not found."""
    with _lock:
        return _documents.get(document_id)


def list_documents() -> list[DocumentInfo]:
    """Retrieve all registered documents, most recent first."""
    with _lock:
        return sorted(_documents.values(), key=lambda d: d.uploaded_at, reverse=True)