"""KB-scoped pgvector cosine-distance retrieval.

Score semantics
---------------
pgvector ``<=>`` returns **cosine distance** in ``[0, 2]`` for unit vectors
(OpenAI embeddings are L2-normalized).

We expose both:
- ``cosine_distance`` — raw ``<=>`` value (lower = closer)
- ``similarity_score`` — ``1.0 - cosine_distance`` (higher = closer)

Threshold filtering uses **similarity_score** (``score >= threshold``), which is
equivalent to ``cosine_distance <= 1.0 - threshold``. Do not pass a distance
value as a similarity threshold.
"""

from __future__ import annotations

import logging
import math
import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import Float, Select, cast, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.embeddings.base import EmbeddingProvider
from app.embeddings.exceptions import EmbeddingDimensionError
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.retrieval.exceptions import InvalidQueryError, InvalidSearchParamsError
from app.retrieval.models import RetrievalHit, RetrievalResult

logger = logging.getLogger("app.retrieval")

# Metadata keys that must never appear in public retrieval results.
_BLOCKED_METADATA_KEYS = frozenset(
    {
        "storage_path",
        "storage_key",
        "absolute_path",
        "path",
        "local_path",
        "openai_api_key",
        "api_key",
    }
)


def cosine_distance_to_similarity(distance: float) -> float:
    """Convert pgvector cosine distance to a similarity score in roughly [-1, 1]."""
    return 1.0 - float(distance)


def validate_search_params(
    *,
    query: str,
    top_k: int,
    similarity_threshold: float | None,
    max_query_length: int,
    max_top_k: int,
    document_ids: Sequence[uuid.UUID] | None = None,
) -> str:
    """Validate query/params. Returns stripped query text."""
    if query is None or not str(query).strip():
        raise InvalidQueryError("Query must not be empty")
    cleaned = str(query).strip()
    if len(cleaned) > max_query_length:
        raise InvalidQueryError("Query exceeds maximum length")
    if top_k < 1:
        raise InvalidSearchParamsError("top_k must be >= 1")
    if top_k > max_top_k:
        raise InvalidSearchParamsError(f"top_k must be <= {max_top_k}")
    if similarity_threshold is not None:
        if not math.isfinite(similarity_threshold):
            raise InvalidSearchParamsError("similarity_threshold must be finite")
        # Cosine similarity for unit vectors is in [-1, 1].
        if similarity_threshold < -1.0 or similarity_threshold > 1.0:
            raise InvalidSearchParamsError(
                "similarity_threshold must be between -1.0 and 1.0"
            )
    if document_ids is not None:
        for doc_id in document_ids:
            if not isinstance(doc_id, uuid.UUID):
                raise InvalidSearchParamsError("document_ids must be UUIDs")
    return cleaned


def _sanitize_metadata(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return {}
    return {
        key: value
        for key, value in raw.items()
        if key not in _BLOCKED_METADATA_KEYS and not str(key).endswith("_path")
    }


def _as_int_tuple(value: Any) -> tuple[int, ...]:
    if value is None:
        return ()
    if isinstance(value, (list, tuple)):
        result: list[int] = []
        for item in value:
            try:
                result.append(int(item))
            except (TypeError, ValueError):
                continue
        return tuple(result)
    return ()


def _as_optional_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


async def search_knowledge_base(
    session: AsyncSession,
    *,
    query: str,
    knowledge_base_id: uuid.UUID,
    provider: EmbeddingProvider,
    settings: Settings | None = None,
    top_k: int | None = None,
    similarity_threshold: float | None = None,
    document_ids: Sequence[uuid.UUID] | None = None,
) -> RetrievalResult:
    """Embed ``query`` and return top-K chunks for one Knowledge Base.

    Always filters by ``knowledge_base_id``. Callers that serve end users must
    verify KB ownership **before** invoking this function.
    """
    resolved = settings or get_settings()
    resolved_top_k = top_k if top_k is not None else resolved.retrieval_default_top_k
    # None argument → fall back to Settings (which may also be None = no filter).
    resolved_threshold = (
        resolved.retrieval_similarity_threshold
        if similarity_threshold is None
        else similarity_threshold
    )

    cleaned = validate_search_params(
        query=query,
        top_k=resolved_top_k,
        similarity_threshold=resolved_threshold,
        max_query_length=resolved.retrieval_max_query_length,
        max_top_k=resolved.retrieval_max_top_k,
        document_ids=document_ids,
    )

    vectors = await provider.embed_texts([cleaned])
    if len(vectors) != 1:
        raise EmbeddingDimensionError("Query embedding response count mismatch")
    query_embedding = vectors[0]
    if len(query_embedding) != resolved.embedding_dimensions:
        raise EmbeddingDimensionError(
            "Query embedding dimension does not match configuration"
        )
    if not all(math.isfinite(value) for value in query_embedding):
        raise EmbeddingDimensionError("Query embedding contains non-finite values")

    # Cast required: without it SQLAlchemy/pgvector may treat <=> as Vector-typed.
    distance_expr = cast(
        DocumentChunk.embedding.op("<=>")(query_embedding),
        Float,
    )

    stmt: Select[Any] = (
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            DocumentChunk.chunk_index,
            DocumentChunk.content,
            DocumentChunk.page_number,
            DocumentChunk.chunk_metadata,
            distance_expr.label("cosine_distance"),
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(Document.knowledge_base_id == knowledge_base_id)
        .where(DocumentChunk.embedding.is_not(None))
        .order_by(distance_expr.asc())
        .limit(resolved_top_k)
    )
    if document_ids:
        stmt = stmt.where(DocumentChunk.document_id.in_(list(document_ids)))
    if resolved_threshold is not None:
        # similarity_score >= threshold ⇔ cosine_distance <= 1 - threshold
        stmt = stmt.where(distance_expr <= (1.0 - resolved_threshold))

    logger.info(
        "vector_search knowledge_base_id=%s top_k=%s threshold=%s document_filter=%s",
        knowledge_base_id,
        resolved_top_k,
        resolved_threshold,
        bool(document_ids),
    )

    rows = (await session.execute(stmt)).all()
    hits: list[RetrievalHit] = []
    for row in rows:
        meta = _sanitize_metadata(row.chunk_metadata)
        distance = float(row.cosine_distance)
        hits.append(
            RetrievalHit(
                chunk_id=row.id,
                document_id=row.document_id,
                chunk_index=row.chunk_index,
                text=row.content,
                cosine_distance=distance,
                similarity_score=cosine_distance_to_similarity(distance),
                source_filename=meta.get("source_filename"),
                source_format=meta.get("source_format"),
                page_number=row.page_number,
                page_numbers=_as_int_tuple(meta.get("page_numbers")),
                section_indexes=_as_int_tuple(meta.get("section_indexes")),
                start_char=_as_optional_int(meta.get("start_char")),
                end_char=_as_optional_int(meta.get("end_char")),
                metadata=meta,
            )
        )

    return RetrievalResult(
        knowledge_base_id=knowledge_base_id,
        query=cleaned,
        hits=tuple(hits),
        top_k=resolved_top_k,
        similarity_threshold=resolved_threshold,
    )
