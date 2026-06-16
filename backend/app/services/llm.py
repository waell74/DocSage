"""
LLM service: build a prompt from retrieved chunks and stream
a response from Ollama (Phi-3-mini).

The prompt is deliberately concise - smaller models like Phi-3-mini
perform better with focused, clearly structured prompts than with
verbose instructions.
"""

import logging
from collections.abc import Iterator

import httpx

from app.config import settings
from app.services.retrieval import retrieve_relevant_chunks
from langchain_core.documents import Document

logger = logging.getLogger(__name__)

# System prompt instructs the model to stay grounded in context.
# "I don't know" is explicitly encouraged to reduce hallucination.
SYSTEM_PROMPT = """You are a helpful assistant that answers questions \
based strictly on the provided document excerpts.

Rules:
- Answer ONLY using the information in the excerpts below.
- If the answer is not in the excerpts, say "I don't have enough \
information in the provided documents to answer that."
- Always mention which part of the document supports your answer \
(e.g. "According to page 2..." or "The document states...").
- Be concise and direct.
- Do not make up information."""


def _format_context(chunks: list[Document]) -> str:
    """
    Format retrieved chunks into a readable context block for the prompt.

    Each chunk is labelled with its source filename and page number so
    the model can reference them naturally in its answer.
    """
    if not chunks:
        return "No relevant excerpts found."

    parts = []
    for i, chunk in enumerate(chunks, start=1):
        filename = chunk.metadata.get("filename", "Unknown file")
        page = chunk.metadata.get("page", 0)
        # Page numbers from PyPDFLoader are 0-indexed; add 1 for display
        page_display = int(page) + 1 if str(page).isdigit() else page
        parts.append(
            f"[Excerpt {i} — {filename}, page {page_display}]\n"
            f"{chunk.page_content.strip()}"
        )

    return "\n\n---\n\n".join(parts)


def _build_prompt(
    question: str,
    context: str,
    chat_history: list[dict],
) -> list[dict]:
    """
    Build the messages list for the Ollama chat API.

    Structure:
      - system: grounding instructions
      - assistant/user pairs from recent history (last 3 turns max)
      - user: context excerpts + current question

    Limiting history to 3 turns keeps the prompt short, which is
    important for Phi-3-mini's 4K context window and response speed.
    """
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    # Append recent chat history (trim to last 3 exchanges = 6 messages)
    recent_history = chat_history[-6:] if len(chat_history) > 6 else chat_history
    messages.extend(recent_history)

    # Final user message: context + question
    user_content = (
        f"Document excerpts:\n\n{context}\n\n"
        f"Question: {question}"
    )
    messages.append({"role": "user", "content": user_content})

    return messages


def stream_chat_response(
    question: str,
    document_id: str | None = None,
    chat_history: list[dict] | None = None,
) -> Iterator[str]:
    """
    Full RAG pipeline: retrieve → build prompt → stream LLM response.

    Yields text tokens one at a time as they arrive from Ollama,
    so the frontend can display them progressively rather than waiting
    for the full response.

    Args:
        question: The user's question.
        document_id: Optional - restrict retrieval to one document.
        chat_history: List of previous {"role": ..., "content": ...}
                      dicts for conversational context.

    Yields:
        String tokens from the LLM response.

    Raises:
        RuntimeError: If Ollama is unreachable or returns an error.
    """
    if chat_history is None:
        chat_history = []

    # Step 1: Retrieve relevant chunks
    chunks = retrieve_relevant_chunks(question, document_id)

    # Step 2: Format context
    context = _format_context(chunks)

    # Step 3: Build prompt
    messages = _build_prompt(question, context, chat_history)

    logger.info(
        "Sending prompt to Ollama (model=%s, chunks=%d)",
        settings.OLLAMA_MODEL,
        len(chunks),
    )

    # Step 4: Stream response from Ollama
    # We use httpx directly (not LangChain's Ollama wrapper) for reliable
    # streaming support and straightforward error handling.
    try:
        with httpx.Client(
            timeout=httpx.Timeout(
                connect=10.0,    # fail fast if Ollama isn't running
                read=600.0,      # wait up to 10 minutes for first/next token
                write=30.0,
                pool=10.0,
            )
        ) as client:
            with client.stream( 
                "POST",
                f"{settings.OLLAMA_BASE_URL}/api/chat",
                json={
                    "model": settings.OLLAMA_MODEL,
                    "messages": messages,
                    "stream": True,
                    "keep_alive": "10m",   # ← add this line
                    "options": {
                        # Lower temperature = more factual, less creative.
                        # Good for RAG where we want grounded answers.
                        "temperature": 0.1,
                        "num_predict": 512,  # max tokens to generate
                    },
                },
            ) as response:
                if response.status_code != 200:
                    error_body = response.read().decode()
                    raise RuntimeError(
                        f"Ollama returned {response.status_code}: {error_body}"
                    )

                for line in response.iter_lines():
                    if not line:
                        continue
                    import json
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    token = data.get("message", {}).get("content", "")
                    if token:
                        yield token

                    # Ollama sets "done": true on the final chunk
                    if data.get("done"):
                        # Log token usage if available
                        if "prompt_eval_count" in data:
                            logger.info(
                                "Ollama usage: prompt_tokens=%d, response_tokens=%d",
                                data.get("prompt_eval_count", 0),
                                data.get("eval_count", 0),
                            )
                        break

    except httpx.ConnectError as exc:
        raise RuntimeError(
            f"Cannot connect to Ollama at {settings.OLLAMA_BASE_URL}. "
            "Make sure Ollama is running (check system tray or run 'ollama serve')."
        ) from exc
    except httpx.TimeoutException as exc:
        raise RuntimeError(
            "Ollama request timed out. The model may be loading — "
            "try again in a few seconds."
        ) from exc


def get_sources_for_response(
    question: str,
    document_id: str | None = None,
) -> list[dict]:
    """
    Return source chunk metadata for a question without generating a
    full LLM response. Used to attach citation info to chat responses.
    """
    chunks = retrieve_relevant_chunks(question, document_id)
    sources = []
    for chunk in chunks:
        page = chunk.metadata.get("page", 0)
        page_display = int(page) + 1 if str(page).isdigit() else page
        sources.append({
            "filename": chunk.metadata.get("filename", "Unknown"),
            "page": page_display,
            "chunk_index": chunk.metadata.get("chunk_index", 0),
            "preview": chunk.page_content.strip()[:150] + "..."
            if len(chunk.page_content) > 150
            else chunk.page_content.strip(),
        })
    return sources