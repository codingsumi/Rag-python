"""RAG answer generation: retrieve → context → grounded LLM → citations."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.embeddings.base import EmbeddingProvider
from app.rag.context_builder import build_context
from app.rag.exceptions import InvalidQuestionError
from app.rag.llm import OpenAILLMClient
from app.rag.models import (
    BuiltContext,
    Citation,
    ContextChunk,
    RagAnswerResult,
    RagStreamEvent,
)
from app.rag.prompts import SYSTEM_PROMPT_VERSION
from app.retrieval.models import RetrievalHit
from app.retrieval.service import search_knowledge_base

logger = logging.getLogger("app.rag")

NO_CONTEXT_ANSWER = (
    "The knowledge base does not contain enough relevant information "
    "to answer this question."
)


@dataclass(frozen=True, slots=True)
class PreparedRag:
    """Retrieval + context ready for generation or streaming."""

    question: str
    retrieved_count: int
    context: BuiltContext | None
    no_context: bool


def validate_question(question: str, *, max_length: int) -> str:
    """Validate and strip the user question."""
    if question is None or not str(question).strip():
        raise InvalidQuestionError("Question must not be empty")
    cleaned = str(question).strip()
    if len(cleaned) > max_length:
        raise InvalidQuestionError("Question exceeds maximum length")
    return cleaned


def citation_from_chunk(chunk: ContextChunk) -> Citation:
    """Build a citation strictly from context-chunk metadata."""
    return Citation(
        document_id=chunk.document_id,
        chunk_id=chunk.chunk_id,
        chunk_index=chunk.chunk_index,
        source_filename=chunk.source_filename,
        source_format=chunk.source_format,
        page_number=chunk.page_number,
        page_numbers=chunk.page_numbers,
        section_indexes=chunk.section_indexes,
        start_char=chunk.start_char,
        end_char=chunk.end_char,
    )


def resolve_citations(
    cited_ids: Sequence[str],
    context: BuiltContext,
) -> tuple[Citation, ...]:
    """Map LLM citation IDs to context chunks; drop unknowns and duplicates.

    Ordering follows first occurrence in the LLM list (answer usage order).
    Unknown IDs are rejected (logged), never fabricated.
    """
    by_id = {str(chunk.chunk_id): chunk for chunk in context.chunks}
    citations: list[Citation] = []
    seen: set[str] = set()
    rejected = 0

    for raw_id in cited_ids:
        key = str(raw_id).strip()
        if not key:
            rejected += 1
            continue
        if key in seen:
            continue
        chunk = by_id.get(key)
        if chunk is None:
            rejected += 1
            logger.warning("citation_rejected unknown_chunk_id=%s", key)
            continue
        seen.add(key)
        citations.append(citation_from_chunk(chunk))

    if rejected:
        logger.info("citations_rejected count=%s", rejected)

    return tuple(citations)


def _no_context_result(
    *,
    retrieved_count: int,
    model: str | None,
) -> RagAnswerResult:
    return RagAnswerResult(
        answer=NO_CONTEXT_ANSWER,
        citations=(),
        retrieved_chunks_count=retrieved_count,
        context_chunks_count=0,
        model=model,
        usage=None,
        finish_reason=None,
        no_context=True,
        prompt_version=None,
    )


async def prepare_rag(
    session: AsyncSession,
    *,
    question: str,
    knowledge_base_id: uuid.UUID,
    embedding_provider: EmbeddingProvider,
    settings: Settings | None = None,
    top_k: int | None = None,
    similarity_threshold: float | None = None,
    document_ids: Sequence[uuid.UUID] | None = None,
) -> PreparedRag:
    """Validate, retrieve, and build context (shared by sync + stream paths)."""
    resolved = settings or get_settings()
    cleaned = validate_question(
        question,
        max_length=resolved.rag_max_question_length,
    )

    retrieval = await search_knowledge_base(
        session,
        query=cleaned,
        knowledge_base_id=knowledge_base_id,
        provider=embedding_provider,
        settings=resolved,
        top_k=top_k,
        similarity_threshold=similarity_threshold,
        document_ids=document_ids,
    )
    hits: tuple[RetrievalHit, ...] = retrieval.hits
    retrieved_count = len(hits)

    if retrieved_count == 0:
        logger.info(
            "rag_no_context knowledge_base_id=%s reason=no_hits",
            knowledge_base_id,
        )
        return PreparedRag(
            question=cleaned,
            retrieved_count=0,
            context=None,
            no_context=True,
        )

    context = build_context(
        hits,
        max_context_tokens=resolved.rag_max_context_tokens,
    )
    if not context.chunks:
        logger.info(
            "rag_no_context knowledge_base_id=%s reason=empty_context",
            knowledge_base_id,
        )
        return PreparedRag(
            question=cleaned,
            retrieved_count=retrieved_count,
            context=None,
            no_context=True,
        )

    return PreparedRag(
        question=cleaned,
        retrieved_count=retrieved_count,
        context=context,
        no_context=False,
    )


async def generate_answer(
    session: AsyncSession,
    *,
    question: str,
    knowledge_base_id: uuid.UUID,
    embedding_provider: EmbeddingProvider,
    llm_client: OpenAILLMClient,
    settings: Settings | None = None,
    top_k: int | None = None,
    similarity_threshold: float | None = None,
    document_ids: Sequence[uuid.UUID] | None = None,
) -> RagAnswerResult:
    """Retrieve KB chunks and generate a grounded answer with citations.

    Callers that serve end users must verify Knowledge Base ownership
    **before** invoking this function. This service only scopes retrieval
    by ``knowledge_base_id``; it does not perform ownership checks.

    When retrieval returns no hits (including threshold filtering already
    applied by the retrieval service), the LLM is **not** called.
    """
    prepared = await prepare_rag(
        session,
        question=question,
        knowledge_base_id=knowledge_base_id,
        embedding_provider=embedding_provider,
        settings=settings,
        top_k=top_k,
        similarity_threshold=similarity_threshold,
        document_ids=document_ids,
    )
    if prepared.no_context or prepared.context is None:
        return _no_context_result(
            retrieved_count=prepared.retrieved_count,
            model=llm_client.model,
        )

    parsed, usage, finish_reason = await llm_client.generate_grounded_answer(
        question=prepared.question,
        context_text=prepared.context.formatted_text,
    )
    citations = resolve_citations(parsed.citation_chunk_ids, prepared.context)

    logger.info(
        "rag_answer knowledge_base_id=%s retrieved=%s context=%s citations=%s",
        knowledge_base_id,
        prepared.retrieved_count,
        len(prepared.context.chunks),
        len(citations),
    )

    return RagAnswerResult(
        answer=parsed.answer.strip(),
        citations=citations,
        retrieved_chunks_count=prepared.retrieved_count,
        context_chunks_count=len(prepared.context.chunks),
        model=llm_client.model,
        usage=usage,
        finish_reason=finish_reason,
        no_context=False,
        prompt_version=SYSTEM_PROMPT_VERSION,
    )


async def stream_answer(
    session: AsyncSession,
    *,
    question: str,
    knowledge_base_id: uuid.UUID,
    embedding_provider: EmbeddingProvider,
    llm_client: OpenAILLMClient,
    settings: Settings | None = None,
    top_k: int | None = None,
    similarity_threshold: float | None = None,
    document_ids: Sequence[uuid.UUID] | None = None,
) -> AsyncIterator[RagStreamEvent]:
    """Stream grounded answer tokens, then a final ``result`` event.

    Reuses the same retrieval, context builder, and citation validation as
    ``generate_answer``. Empty retrieval skips the LLM and streams the
    no-context message as tokens.
    """
    prepared = await prepare_rag(
        session,
        question=question,
        knowledge_base_id=knowledge_base_id,
        embedding_provider=embedding_provider,
        settings=settings,
        top_k=top_k,
        similarity_threshold=similarity_threshold,
        document_ids=document_ids,
    )

    if prepared.no_context or prepared.context is None:
        result = _no_context_result(
            retrieved_count=prepared.retrieved_count,
            model=llm_client.model,
        )
        yield RagStreamEvent(type="token", text=result.answer)
        yield RagStreamEvent(type="result", result=result)
        return

    context = prepared.context
    answer = ""
    usage = None
    finish_reason = None

    async for event in llm_client.stream_answer_text(
        question=prepared.question,
        context_text=context.formatted_text,
    ):
        kind = event[0]
        if kind == "token":
            yield RagStreamEvent(type="token", text=str(event[1]))
        elif kind == "done":
            answer, usage, finish_reason = event[1]

    citation_ids = await llm_client.extract_citation_ids(
        question=prepared.question,
        answer=answer,
        context_text=context.formatted_text,
    )
    citations = resolve_citations(citation_ids, context)

    logger.info(
        "rag_stream_answer knowledge_base_id=%s retrieved=%s context=%s citations=%s",
        knowledge_base_id,
        prepared.retrieved_count,
        len(context.chunks),
        len(citations),
    )

    yield RagStreamEvent(
        type="result",
        result=RagAnswerResult(
            answer=answer.strip(),
            citations=citations,
            retrieved_chunks_count=prepared.retrieved_count,
            context_chunks_count=len(context.chunks),
            model=llm_client.model,
            usage=usage,
            finish_reason=finish_reason,
            no_context=False,
            prompt_version=SYSTEM_PROMPT_VERSION,
        ),
    )
