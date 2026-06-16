"""
Centralized application configuration.

Uses pydantic-settings to load values from environment variables,
with sensible defaults for local development. This keeps all
tunable parameters (model names, chunk sizes, paths) in one place
rather than scattered as magic numbers across the codebase.
"""

from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # --- Paths ---
    # BASE_DIR points to backend/app/ regardless of where the app is run from
    BASE_DIR: Path = Path(__file__).resolve().parent
    UPLOAD_DIR: Path = BASE_DIR / "data" / "uploads"
    CHROMA_DIR: Path = BASE_DIR / "data" / "chroma_db"

    # --- Embedding model ---
    # Small, CPU-friendly model (~80MB) - good fit for 8GB RAM systems
    EMBEDDING_MODEL_NAME: str = "all-MiniLM-L6-v2"

    # --- LLM (Ollama) ---
    # OLLAMA_BASE_URL: str = "http://host.docker.internal:11434"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "phi3:mini"

    # --- Chunking ---
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 100

    # --- Retrieval ---
    RETRIEVAL_TOP_K: int = 3

    # --- Upload limits ---
    MAX_UPLOAD_SIZE_MB: int = 20
    ALLOWED_EXTENSIONS: set[str] = {".pdf", ".docx", ".txt"}

    # --- Chroma ---
    CHROMA_COLLECTION_NAME: str = "documents"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

# Ensure data directories exist at startup
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
settings.CHROMA_DIR.mkdir(parents=True, exist_ok=True)