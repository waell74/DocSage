"""
Ingestion pipeline: load -> chunk -> embed -> store.

Each uploaded document goes through this pipeline once, sequentially.
Sequential (not parallel) processing is a deliberate choice given the
8GB RAM constraint - running multiple documents through embedding at
once risks memory spikes.
"""

import logging
from pathlib import Path

from langchain_community.document_loaders import (
    PyPDFLoader,
    Docx2txtLoader,
    TextLoader,
)
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma
from langchain_core.documents import Document

from app.config import settings

logger = logging.getLogger(__name__)

# --- Embedding model: loaded once, reused across all requests ---
# Loading this at module level (not per-request) avoids reloading the
# model from disk on every upload, which would be slow and memory-heavy.
_embeddings: HuggingFaceEmbeddings | None = None


def get_embeddings() -> HuggingFaceEmbeddings:
    """Lazily load and cache the embedding model (singleton pattern)."""
    global _embeddings
    if _embeddings is None:
        logger.info("Loading embedding model: %s", settings.EMBEDDING_MODEL_NAME)
        _embeddings = HuggingFaceEmbeddings(
            model_name=settings.EMBEDDING_MODEL_NAME,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
        logger.info("Embedding model loaded.")
    return _embeddings


# --- Vector store: loaded once, reused across all requests ---
_vectorstore: Chroma | None = None


def get_vectorstore() -> Chroma:
    """Lazily create/load the persistent Chroma vector store (singleton)."""
    global _vectorstore
    if _vectorstore is None:
        logger.info("Initializing Chroma vector store at %s", settings.CHROMA_DIR)
        _vectorstore = Chroma(
            collection_name=settings.CHROMA_COLLECTION_NAME,
            embedding_function=get_embeddings(),
            persist_directory=str(settings.CHROMA_DIR),
        )
        logger.info("Chroma vector store ready.")
    return _vectorstore


def _load_document(file_path: Path) -> list[Document]:
    """
    Load a document file into LangChain Document objects.

    Each Document corresponds to one page (PDF) or the whole file
    (DOCX/TXT), with metadata like source filename and page number.
    Raises ValueError for unsupported extensions.
    """
    suffix = file_path.suffix.lower()

    if suffix == ".pdf":
        loader = PyPDFLoader(str(file_path))
    elif suffix == ".docx":
        loader = Docx2txtLoader(str(file_path))
    elif suffix == ".txt":
        loader = TextLoader(str(file_path), encoding="utf-8")
    else:
        raise ValueError(f"Unsupported file type: {suffix}")

    docs = loader.load()
    logger.info("Loaded %d page(s)/section(s) from %s", len(docs), file_path.name)
    return docs


def _chunk_documents(docs: list[Document]) -> list[Document]:
    """
    Split loaded documents into smaller overlapping chunks.

    RecursiveCharacterTextSplitter tries to split on paragraph breaks
    first, then sentences, then words - preserving semantic boundaries
    where possible rather than cutting mid-sentence.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_documents(docs)
    logger.info("Split into %d chunk(s)", len(chunks))
    return chunks


def _tag_chunks(chunks: list[Document], document_id: str, filename: str) -> list[Document]:
    """
    Attach document_id and filename to every chunk's metadata.

    This is what makes per-document filtering and source citations
    possible later in the retrieval/response phase. Without this,
    chunks in Chroma would be indistinguishable from each other.
    """
    for i, chunk in enumerate(chunks):
        chunk.metadata["document_id"] = document_id
        chunk.metadata["filename"] = filename
        chunk.metadata["chunk_index"] = i
        # PyPDFLoader sets metadata["page"]; other loaders may not.
        # Default to 0 so downstream code can rely on the key existing.
        chunk.metadata.setdefault("page", 0)
    return chunks


def ingest_document(file_path: Path, document_id: str, filename: str) -> int:
    """
    Run the full ingestion pipeline for one document.

    Returns the number of chunks created and stored. Raises on any
    failure - the caller (background task) is responsible for catching
    this and updating the document's status accordingly.
    """
    logger.info("Starting ingestion for document_id=%s (%s)", document_id, filename)

    docs = _load_document(file_path)

    if not docs or all(not d.page_content.strip() for d in docs):
        raise ValueError(
            "No extractable text found in document. "
            "It may be a scanned/image-only PDF, which requires OCR (not yet supported)."
        )

    chunks = _chunk_documents(docs)
    chunks = _tag_chunks(chunks, document_id, filename)

    vectorstore = get_vectorstore()

    # Embed and add in small batches to limit peak memory usage during
    # embedding - important on 8GB systems with large documents.
    batch_size = 16
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        vectorstore.add_documents(batch)
        logger.info(
            "Embedded and stored batch %d-%d of %d chunks",
            i, min(i + batch_size, len(chunks)), len(chunks),
        )

    logger.info("Ingestion complete for document_id=%s: %d chunks stored", document_id, len(chunks))
    return len(chunks)