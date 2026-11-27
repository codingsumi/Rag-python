"""OpenAI embedding provider (async SDK)."""

from __future__ import annotations

import asyncio
import logging
import math
from collections.abc import Sequence
from typing import Any

from openai import (
    APIConnectionError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    PermissionDeniedError,
    RateLimitError,
)

from app.core.config import Settings
from app.embeddings.exceptions import (
    EmbeddingAuthenticationError,
    EmbeddingDimensionError,
    EmbeddingRateLimitError,
    EmbeddingTimeoutError,
    EmbeddingTransientError,
    InvalidEmbeddingResponseError,
    MissingAPIKeyError,
)

logger = logging.getLogger("app.embeddings")


class OpenAIEmbeddingProvider:
    """Batch OpenAI embeddings with bounded retries (no request body logging)."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: AsyncOpenAI | None = None,
    ) -> None:
        api_key = (settings.openai_api_key or "").strip()
        if not api_key and client is None:
            raise MissingAPIKeyError("OpenAI API key is not configured")

        self._model = settings.embedding_model
        self._dimensions = settings.embedding_dimensions
        self._timeout = settings.embedding_timeout
        self._max_retries = settings.embedding_max_retries
        self._owns_client = client is None
        self._client = client or AsyncOpenAI(
            api_key=api_key,
            timeout=self._timeout,
            max_retries=0,  # application-level backoff
        )

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []

        attempt = 0
        while True:
            try:
                response = await self._client.embeddings.create(
                    model=self._model,
                    input=list(texts),
                    dimensions=self._dimensions,
                )
                return self._parse_response(response, expected=len(texts))
            except AuthenticationError as exc:
                raise EmbeddingAuthenticationError(
                    "Embedding provider authentication failed"
                ) from exc
            except (PermissionDeniedError, BadRequestError) as exc:
                raise InvalidEmbeddingResponseError(
                    "Embedding provider rejected the request"
                ) from exc
            except RateLimitError as exc:
                if attempt >= self._max_retries:
                    raise EmbeddingRateLimitError(
                        "Embedding provider rate limit exceeded"
                    ) from exc
                await self._backoff(attempt)
                attempt += 1
            except APITimeoutError as exc:
                if attempt >= self._max_retries:
                    raise EmbeddingTimeoutError(
                        "Embedding provider request timed out"
                    ) from exc
                await self._backoff(attempt)
                attempt += 1
            except (APIConnectionError, InternalServerError) as exc:
                if attempt >= self._max_retries:
                    raise EmbeddingTransientError(
                        "Embedding provider temporarily unavailable"
                    ) from exc
                await self._backoff(attempt)
                attempt += 1

    def _parse_response(self, response: Any, *, expected: int) -> list[list[float]]:
        data = getattr(response, "data", None)
        if data is None:
            raise InvalidEmbeddingResponseError("Embedding response missing data")
        if len(data) != expected:
            raise InvalidEmbeddingResponseError(
                "Embedding response count does not match input count"
            )

        # OpenAI may return items out of order — sort by index.
        ordered = sorted(data, key=lambda item: getattr(item, "index", 0))
        vectors: list[list[float]] = []
        for item in ordered:
            embedding = getattr(item, "embedding", None)
            if embedding is None:
                raise InvalidEmbeddingResponseError("Embedding item missing vector")
            vector = [float(value) for value in embedding]
            if len(vector) != self._dimensions:
                raise EmbeddingDimensionError(
                    "Embedding dimension does not match configuration"
                )
            if not all(math.isfinite(value) for value in vector):
                raise InvalidEmbeddingResponseError(
                    "Embedding contains non-finite values"
                )
            vectors.append(vector)

        logger.info(
            "embeddings_created model=%s count=%s dimensions=%s",
            self._model,
            expected,
            self._dimensions,
        )
        return vectors

    async def _backoff(self, attempt: int) -> None:
        delay = min(2**attempt, 8)
        logger.warning(
            "embedding_retry attempt=%s delay_seconds=%s",
            attempt + 1,
            delay,
        )
        await asyncio.sleep(delay)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.close()
