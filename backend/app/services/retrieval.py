"""
Retrieval service: embed a query and fetch the most relevant chunks
from the Chroma vector store.

Kept separate from ingestion.py so the two pipelines (storing vs.
querying) stay independent and testable on their own.
"""

import logging

from langchain_core.documents import Document

from app.config import settings
from app.services.ingestion import get_embeddings, get_vectorstore

logger = logging.getLogger(__name__)


def retrieve_relevant_chunks(
    query: str,
    document_id: str | None = None,
) -> list[Document]:
    """
    Embed the query and return the top-k most similar chunks.

    Args:
        query: The user's question in natural language.
        document_id: If provided, restrict search to chunks from this
                     document only. If None, search across all documents.

    Returns:
        List of LangChain Document objects, each with page_content
        (the chunk text) and metadata (filename, page, chunk_index).
    """
    vectorstore = get_vectorstore()

    # Build an optional metadata filter to scope retrieval to one document.
    # This uses Chroma's built-in metadata filtering - no need to maintain
    # separate collections per document.
    search_kwargs: dict = {"k": settings.RETRIEVAL_TOP_K}
    if document_id:
        search_kwargs["filter"] = {"document_id": document_id}

    retriever = vectorstore.as_retriever(search_kwargs=search_kwargs)
    chunks = retriever.invoke(query)

    logger.info(
        "Retrieved %d chunk(s) for query (document_id=%s): %.80s...",
        len(chunks),
        document_id or "all",
        query,
    )

    for i, chunk in enumerate(chunks):
        logger.debug(
            "Chunk %d | file=%s | page=%s | preview=%.60s",
            i,
            chunk.metadata.get("filename", "?"),
            chunk.metadata.get("page", "?"),
            chunk.page_content.replace("\n", " "),
        )

    return chunks