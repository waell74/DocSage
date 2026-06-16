"""
FastAPI application entrypoint.
"""

import logging

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path

from app.logging_config import setup_logging
from app.config import settings
from app.routers import upload, chat

setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Document RAG Chatbot",
    description="A local, document-grounded chatbot using RAG, Chroma, and a local LLM.",
    version="0.1.0",
)

app.include_router(upload.router)
app.include_router(chat.router)


@app.get("/health")
def health_check():
    return {"status": "ok"}


# FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"

# In Docker: __file__ is /app/app/main.py, so two parents = /app
# Locally:   __file__ is backend/app/main.py, so two parents = backend/
# We try two parents first, then fall back to three parents for local dev
_two_up = Path(__file__).resolve().parent.parent / "frontend"
_three_up = Path(__file__).resolve().parent.parent.parent / "frontend"
FRONTEND_DIR = _two_up if _two_up.exists() else _three_up

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

    @app.get("/")
    def serve_index():
        return FileResponse(FRONTEND_DIR / "index.html")

    @app.get("/upload-page")
    def serve_upload_page():
        return FileResponse(FRONTEND_DIR / "upload.html")
else:
    logger.warning(
        "Frontend directory not found at %s - static files will not be served.",
        FRONTEND_DIR,
    )

logger.info("FastAPI app initialized.")
logger.info("Embedding model: %s", settings.EMBEDDING_MODEL_NAME)
logger.info("LLM model: %s (via %s)", settings.OLLAMA_MODEL, settings.OLLAMA_BASE_URL)