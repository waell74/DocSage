"""
Chat endpoint: POST /chat streams an LLM response grounded in
retrieved document chunks.

Two endpoints:
  POST /chat          — streams the LLM answer token by token (SSE)
  POST /chat/sources  — returns the source chunks without LLM generation
                        (useful for debugging retrieval quality)
"""

import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.models.schemas import ChatRequest, ChatResponse, SourceChunk
from app.services.llm import get_sources_for_response, stream_chat_response

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


def _history_to_dicts(chat_request: ChatRequest) -> list[dict]:
    """Convert Pydantic ChatMessage objects to plain dicts for the LLM service."""
    return [
        {"role": msg.role, "content": msg.content}
        for msg in chat_request.chat_history
    ]


@router.post("/chat")
async def chat(request: ChatRequest) -> StreamingResponse:
    """
    Stream a RAG-grounded answer to the user's question.

    Response is text/event-stream (Server-Sent Events). Each chunk is
    a plain text token. The frontend appends tokens to the display as
    they arrive, giving the appearance of the model "typing".
    """
    logger.info(
        "Chat request: document_id=%s | question=%.80s",
        request.document_id or "all docs",
        request.question,
    )

    def token_generator():
        try:
            yield f"data: \n\n"  # SSE opening keep-alive
            for token in stream_chat_response(
                question=request.question,
                document_id=request.document_id,
                chat_history=_history_to_dicts(request),
            ):
                # SSE format: "data: <content>\n\n"
                # Replace newlines so each SSE message is a single line
                escaped = token.replace("\n", "\\n")
                yield f"data: {escaped}\n\n"
            yield "data: [DONE]\n\n"
        except RuntimeError as exc:
            logger.error("Chat stream error: %s", exc)
            yield f"data: [ERROR] {exc}\n\n"

    return StreamingResponse(
        token_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # Disable Nginx buffering if deployed
        },
    )


@router.post("/chat/sources", response_model=ChatResponse)
async def get_sources(request: ChatRequest) -> ChatResponse:
    """
    Return the source chunks that would be used to answer a question,
    without calling the LLM. Useful for testing retrieval quality.
    """
    try:
        sources = get_sources_for_response(
            question=request.question,
            document_id=request.document_id,
        )
    except Exception as exc:
        logger.exception("Source retrieval failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return ChatResponse(
        sources=[SourceChunk(**s) for s in sources]
    )