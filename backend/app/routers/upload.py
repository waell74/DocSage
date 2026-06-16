"""
Upload-related endpoints: /upload, /status/{document_id}, /documents.

The actual ingestion work runs in a FastAPI BackgroundTask, so the
/upload endpoint returns immediately (the file is "accepted") while
processing continues in the background. The frontend polls /status
to learn when processing finishes.
"""

import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from app.config import settings
from app.models.schemas import (
    DocumentInfo,
    DocumentListResponse,
    DocumentStatus,
    UploadResponse,
)
from app.services import registry
from app.services.ingestion import ingest_document

logger = logging.getLogger(__name__)

router = APIRouter(tags=["documents"])


def _process_document(file_path: Path, document_id: str, filename: str) -> None:
    """
    Background task: runs the ingestion pipeline and updates the
    document registry with the result (ready or failed).

    Any exception here is caught and recorded - if we let it propagate,
    FastAPI would just log it with no way for the user to see *why*
    their upload failed.
    """
    try:
        chunk_count = ingest_document(file_path, document_id, filename)
        registry.mark_ready(document_id, chunk_count)
    except Exception as exc:
        logger.exception("Ingestion failed for document_id=%s", document_id)
        registry.mark_failed(document_id, str(exc))


@router.post("/upload", response_model=UploadResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> UploadResponse:
    """
    Accept a document upload, save it to disk, and start background
    ingestion. Returns immediately with a document_id for status polling.
    """
    # --- Validate extension ---
    suffix = Path(file.filename).suffix.lower()
    if suffix not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported file type '{suffix}'. "
                f"Allowed types: {', '.join(sorted(settings.ALLOWED_EXTENSIONS))}"
            ),
        )

    # --- Validate size ---
    # Read the file into memory once to check size, then write it out.
    # For a 20MB limit this is fine; much larger limits would warrant
    # streaming the check instead.
    contents = await file.read()
    size_mb = len(contents) / (1024 * 1024)
    if size_mb > settings.MAX_UPLOAD_SIZE_MB:
        raise HTTPException(
            status_code=400,
            detail=(
                f"File too large ({size_mb:.1f}MB). "
                f"Maximum allowed size is {settings.MAX_UPLOAD_SIZE_MB}MB."
            ),
        )

    # --- Save to disk ---
    document_id = str(uuid.uuid4())
    safe_filename = Path(file.filename).name  # strip any path components
    saved_path = settings.UPLOAD_DIR / f"{document_id}_{safe_filename}"

    try:
        saved_path.write_bytes(contents)
    except OSError as exc:
        logger.exception("Failed to save uploaded file")
        raise HTTPException(status_code=500, detail="Failed to save uploaded file.") from exc

    logger.info("Saved upload %s as %s", safe_filename, saved_path)

    # --- Register and kick off background processing ---
    registry.create_document(document_id, safe_filename)
    background_tasks.add_task(_process_document, saved_path, document_id, safe_filename)

    return UploadResponse(
        document_id=document_id,
        filename=safe_filename,
        status=DocumentStatus.PROCESSING,
        message="File uploaded successfully. Processing has started.",
    )


@router.get("/status/{document_id}", response_model=DocumentInfo)
async def get_status(document_id: str) -> DocumentInfo:
    """Check the processing status of a single document."""
    info = registry.get_document(document_id)
    if info is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return info


@router.get("/documents", response_model=DocumentListResponse)
async def list_documents() -> DocumentListResponse:
    """List all uploaded documents and their statuses."""
    return DocumentListResponse(documents=registry.list_documents())