"""Unit tests for OpenAI embedding provider and batch service (mocked API)."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from openai import (
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    RateLimitError,
)

from app.core.config import Settings
from app.document_processing.models import TextChunk
from app.embeddings.exceptions import (
    EmbeddingAuthenticationError,
    EmbeddingDimensionError,
    EmbeddingRateLimitError,
    EmbeddingTimeoutError,
    EmptyChunkTextError,
    InvalidEmbeddingResponseError,
    MissingAPIKeyError,
)
from app.embeddings.openai import OpenAIEmbeddingProvider
from app.embeddings.service import embed_text_chunks


def _settings(**overrides: object) -> Settings:
    base = {
        "openai_api_key": "sk-test-key-not-real",
        "embedding_model": "text-embedding-3-small",
        "embedding_dimensions": 8,  # small for unit tests
        "embedding_batch_size": 2,
        "embedding_timeout": 5.0,
        "embedding_max_retries": 2,
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _chunk(index: int, text: str) -> TextChunk:
    return TextChunk(
        chunk_index=index,
        text=text,
        start_char=0,
        end_char=len(text),
        source_filename="doc.txt",
        source_format="txt",
    )


def _vector(seed: int, dims: int = 8) -> list[float]:
    return [float((seed + i) % 7) for i in range(dims)]


def _response(vectors: list[list[float]], *, shuffle_indexes: bool = False) -> object:
    items = [
        SimpleNamespace(index=index, embedding=vector)
        for index, vector in enumerate(vectors)
    ]
    if shuffle_indexes and len(items) > 1:
        # Return items out of order; provider must sort by `.index`.
        items = list(reversed(items))
    return SimpleNamespace(data=items)


@pytest.fixture
def mock_client() -> MagicMock:
    client = MagicMock()
    client.embeddings = MagicMock()
    client.embeddings.create = AsyncMock()
    client.close = AsyncMock()
    return client


@pytest.mark.asyncio
async def test_missing_api_key_raises() -> None:
    with pytest.raises(MissingAPIKeyError):
        OpenAIEmbeddingProvider(Settings(openai_api_key=""))


@pytest.mark.asyncio
async def test_empty_input_skips_api(mock_client: MagicMock) -> None:
    provider = OpenAIEmbeddingProvider(_settings(), client=mock_client)
    assert await provider.embed_texts([]) == []
    mock_client.embeddings.create.assert_not_called()


@pytest.mark.asyncio
async def test_single_and_multiple_chunks_preserve_order(
    mock_client: MagicMock,
) -> None:
    settings = _settings()
    provider = OpenAIEmbeddingProvider(settings, client=mock_client)
    mock_client.embeddings.create.return_value = _response(
        [_vector(1), _vector(2), _vector(3)],
        shuffle_indexes=True,
    )
    chunks = [_chunk(0, "a"), _chunk(1, "b"), _chunk(2, "c")]
    # batch size 2 → two API calls
    mock_client.embeddings.create.side_effect = [
        _response([_vector(1), _vector(2)], shuffle_indexes=True),
        _response([_vector(3)]),
    ]
    embedded = await embed_text_chunks(chunks, provider=provider, settings=settings)
    assert [item.chunk_index for item in embedded] == [0, 1, 2]
    assert embedded[0].embedding == _vector(1)
    assert embedded[2].embedding == _vector(3)
    assert mock_client.embeddings.create.await_count == 2
    first_call = mock_client.embeddings.create.await_args_list[0].kwargs
    assert first_call["model"] == "text-embedding-3-small"
    assert first_call["dimensions"] == 8


@pytest.mark.asyncio
async def test_invalid_count_and_dimensions(mock_client: MagicMock) -> None:
    provider = OpenAIEmbeddingProvider(_settings(), client=mock_client)
    mock_client.embeddings.create.return_value = _response([_vector(1)])
    with pytest.raises(InvalidEmbeddingResponseError):
        await provider.embed_texts(["a", "b"])

    mock_client.embeddings.create.return_value = _response([[1.0, 2.0]])
    with pytest.raises(EmbeddingDimensionError):
        await provider.embed_texts(["a"])


@pytest.mark.asyncio
async def test_non_finite_values_rejected(mock_client: MagicMock) -> None:
    provider = OpenAIEmbeddingProvider(_settings(), client=mock_client)
    bad = _vector(1)
    bad[0] = float("nan")
    mock_client.embeddings.create.return_value = _response([bad])
    with pytest.raises(InvalidEmbeddingResponseError):
        await provider.embed_texts(["a"])


@pytest.mark.asyncio
async def test_timeout_retries_then_fails(mock_client: MagicMock) -> None:
    provider = OpenAIEmbeddingProvider(
        _settings(embedding_max_retries=1),
        client=mock_client,
    )
    mock_client.embeddings.create.side_effect = APITimeoutError(request=MagicMock())
    with pytest.raises(EmbeddingTimeoutError):
        await provider.embed_texts(["a"])
    assert mock_client.embeddings.create.await_count == 2


@pytest.mark.asyncio
async def test_rate_limit_retries_then_fails(mock_client: MagicMock) -> None:
    provider = OpenAIEmbeddingProvider(
        _settings(embedding_max_retries=1),
        client=mock_client,
    )
    mock_client.embeddings.create.side_effect = RateLimitError(
        message="rate",
        response=MagicMock(status_code=429),
        body=None,
    )
    with pytest.raises(EmbeddingRateLimitError):
        await provider.embed_texts(["a"])
    assert mock_client.embeddings.create.await_count == 2


@pytest.mark.asyncio
async def test_auth_failure_not_retried(mock_client: MagicMock) -> None:
    provider = OpenAIEmbeddingProvider(
        _settings(embedding_max_retries=3),
        client=mock_client,
    )
    mock_client.embeddings.create.side_effect = AuthenticationError(
        message="bad key",
        response=MagicMock(status_code=401),
        body=None,
    )
    with pytest.raises(EmbeddingAuthenticationError):
        await provider.embed_texts(["a"])
    assert mock_client.embeddings.create.await_count == 1


@pytest.mark.asyncio
async def test_bad_request_not_retried(mock_client: MagicMock) -> None:
    provider = OpenAIEmbeddingProvider(_settings(), client=mock_client)
    mock_client.embeddings.create.side_effect = BadRequestError(
        message="bad",
        response=MagicMock(status_code=400),
        body=None,
    )
    with pytest.raises(InvalidEmbeddingResponseError):
        await provider.embed_texts(["a"])


@pytest.mark.asyncio
async def test_empty_chunk_text_rejected(mock_client: MagicMock) -> None:
    provider = OpenAIEmbeddingProvider(_settings(), client=mock_client)
    with pytest.raises(EmptyChunkTextError):
        await embed_text_chunks(
            [_chunk(0, "   ")],
            provider=provider,
            settings=_settings(),
        )
    mock_client.embeddings.create.assert_not_called()


@pytest.mark.asyncio
async def test_api_key_not_logged(
    mock_client: MagicMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = _settings(openai_api_key="sk-super-secret-value")
    provider = OpenAIEmbeddingProvider(settings, client=mock_client)
    mock_client.embeddings.create.return_value = _response([_vector(1)])
    with caplog.at_level(logging.INFO, logger="app.embeddings"):
        await provider.embed_texts(["hello"])
    joined = " ".join(record.getMessage() for record in caplog.records)
    assert "sk-super-secret-value" not in joined
    assert "hello" not in joined
