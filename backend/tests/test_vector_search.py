"""Vector similarity search tests (mocked embeddings + real pgvector)."""

from __future__ import annotations

import math
import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.session import create_db_engine, create_session_factory
from app.embeddings.exceptions import EmbeddingDimensionError
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.enums import DocumentStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.retrieval.exceptions import InvalidQueryError, InvalidSearchParamsError
from app.retrieval.service import (
    cosine_distance_to_similarity,
    search_knowledge_base,
    validate_search_params,
)


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "app_env": "test",
        "debug": False,
        "log_level": "WARNING",
        "openai_api_key": "sk-test",
        "embedding_dimensions": 1536,
        "retrieval_default_top_k": 5,
        "retrieval_max_top_k": 20,
        "retrieval_similarity_threshold": None,
        "retrieval_max_query_length": 100,
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _unit_vector(axis: int, dims: int = 1536) -> list[float]:
    vector = [0.0] * dims
    vector[axis % dims] = 1.0
    return vector


class FakeProvider:
    """Return a fixed query embedding; track calls."""

    def __init__(
        self, vector: list[float] | None = None, *, error: Exception | None = None
    ):
        self.vector = vector or _unit_vector(0)
        self.error = error
        self.calls: list[list[str]] = []

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        if self.error is not None:
            raise self.error
        if len(self.vector) != 1536 and texts:
            # allow intentional wrong dims in some tests via vector length
            pass
        return [list(self.vector) for _ in texts]

    async def aclose(self) -> None:
        return None


@pytest.fixture
def settings() -> Settings:
    return _settings()


@pytest.fixture
async def session_factory(settings: Settings) -> AsyncIterator[async_sessionmaker]:
    engine = create_db_engine(settings)
    factory = create_session_factory(engine)
    yield factory
    await engine.dispose()


async def _seed_kb_with_chunks(
    session: AsyncSession,
    *,
    vectors: list[tuple[str, list[float], dict]],
) -> tuple[User, KnowledgeBase, Document]:
    user = User(
        email=f"search.{uuid.uuid4().hex[:10]}@example.com",
        hashed_password="x" * 60,
        is_active=True,
    )
    session.add(user)
    await session.flush()
    kb = KnowledgeBase(user_id=user.id, name="Search KB", description=None)
    session.add(kb)
    await session.flush()
    document = Document(
        knowledge_base_id=kb.id,
        filename="guide.txt",
        file_type="text/plain",
        file_size=100,
        storage_path=f"{kb.id}/{uuid.uuid4()}.txt",
        status=DocumentStatus.PENDING,
    )
    session.add(document)
    await session.flush()
    for index, (text, embedding, meta) in enumerate(vectors):
        session.add(
            DocumentChunk(
                document_id=document.id,
                content=text,
                chunk_index=index,
                page_number=meta.get("page_number"),
                chunk_metadata={
                    "source_filename": "guide.txt",
                    "source_format": "txt",
                    "start_char": index * 10,
                    "end_char": index * 10 + len(text),
                    "page_numbers": meta.get("page_numbers", []),
                    "section_indexes": meta.get("section_indexes", [index]),
                    "storage_path": "SHOULD_NOT_LEAK",
                    **{
                        k: v
                        for k, v in meta.items()
                        if k
                        not in {
                            "page_number",
                            "page_numbers",
                            "section_indexes",
                        }
                    },
                },
                embedding=embedding,
            )
        )
    await session.commit()
    await session.refresh(user)
    await session.refresh(kb)
    await session.refresh(document)
    return user, kb, document


# --- Validation ---


def test_query_validation() -> None:
    with pytest.raises(InvalidQueryError):
        validate_search_params(
            query="  ",
            top_k=5,
            similarity_threshold=None,
            max_query_length=100,
            max_top_k=20,
        )
    with pytest.raises(InvalidQueryError):
        validate_search_params(
            query="x" * 101,
            top_k=5,
            similarity_threshold=None,
            max_query_length=100,
            max_top_k=20,
        )
    cleaned = validate_search_params(
        query="  hello  ",
        top_k=5,
        similarity_threshold=None,
        max_query_length=100,
        max_top_k=20,
    )
    assert cleaned == "hello"


def test_invalid_top_k_and_threshold() -> None:
    with pytest.raises(InvalidSearchParamsError):
        validate_search_params(
            query="q",
            top_k=0,
            similarity_threshold=None,
            max_query_length=100,
            max_top_k=20,
        )
    with pytest.raises(InvalidSearchParamsError):
        validate_search_params(
            query="q",
            top_k=21,
            similarity_threshold=None,
            max_query_length=100,
            max_top_k=20,
        )
    with pytest.raises(InvalidSearchParamsError):
        validate_search_params(
            query="q",
            top_k=5,
            similarity_threshold=1.5,
            max_query_length=100,
            max_top_k=20,
        )
    with pytest.raises(InvalidSearchParamsError):
        validate_search_params(
            query="q",
            top_k=5,
            similarity_threshold=float("nan"),
            max_query_length=100,
            max_top_k=20,
        )


def test_similarity_conversion() -> None:
    assert cosine_distance_to_similarity(0.0) == 1.0
    assert cosine_distance_to_similarity(1.0) == 0.0
    assert math.isclose(cosine_distance_to_similarity(0.25), 0.75)


@pytest.mark.asyncio
async def test_empty_query_does_not_call_provider(
    session_factory: async_sessionmaker,
    settings: Settings,
) -> None:
    provider = FakeProvider()
    async with session_factory() as session:
        with pytest.raises(InvalidQueryError):
            await search_knowledge_base(
                session,
                query="   ",
                knowledge_base_id=uuid.uuid4(),
                provider=provider,
                settings=settings,
            )
    assert provider.calls == []


# --- Integration ---


@pytest.mark.asyncio
async def test_ordering_topk_threshold_and_metadata(
    session_factory: async_sessionmaker,
    settings: Settings,
) -> None:
    async with session_factory() as session:
        _user, kb, document = await _seed_kb_with_chunks(
            session,
            vectors=[
                (
                    "axis zero content",
                    _unit_vector(0),
                    {"page_number": 1, "page_numbers": [1], "section_indexes": [0]},
                ),
                (
                    "axis one content",
                    _unit_vector(1),
                    {"page_number": 2, "page_numbers": [2], "section_indexes": [1]},
                ),
                (
                    "axis two content",
                    _unit_vector(2),
                    {"page_numbers": [3], "section_indexes": [2]},
                ),
            ],
        )
        provider = FakeProvider(_unit_vector(0))
        result = await search_knowledge_base(
            session,
            query="find zero",
            knowledge_base_id=kb.id,
            provider=provider,
            settings=settings,
            top_k=2,
        )
        assert len(provider.calls) == 1
        assert provider.calls[0] == ["find zero"]
        assert len(result.hits) == 2
        assert result.hits[0].text == "axis zero content"
        assert result.hits[0].cosine_distance <= result.hits[1].cosine_distance
        assert math.isclose(result.hits[0].cosine_distance, 0.0, abs_tol=1e-6)
        assert math.isclose(result.hits[0].similarity_score, 1.0, abs_tol=1e-6)
        assert result.hits[0].source_filename == "guide.txt"
        assert result.hits[0].source_format == "txt"
        assert result.hits[0].page_number == 1
        assert result.hits[0].page_numbers == (1,)
        assert result.hits[0].section_indexes == (0,)
        assert result.hits[0].start_char == 0
        assert result.hits[0].document_id == document.id
        assert "storage_path" not in result.hits[0].metadata

        # Threshold: only near-exact matches
        filtered = await search_knowledge_base(
            session,
            query="find zero",
            knowledge_base_id=kb.id,
            provider=provider,
            settings=settings,
            top_k=5,
            similarity_threshold=0.99,
        )
        assert len(filtered.hits) == 1
        assert filtered.hits[0].text == "axis zero content"


@pytest.mark.asyncio
async def test_document_filter_and_empty_results(
    session_factory: async_sessionmaker,
    settings: Settings,
) -> None:
    async with session_factory() as session:
        _user, kb, document = await _seed_kb_with_chunks(
            session,
            vectors=[("only", _unit_vector(0), {"page_numbers": [1]})],
        )
        provider = FakeProvider(_unit_vector(0))
        empty = await search_knowledge_base(
            session,
            query="q",
            knowledge_base_id=kb.id,
            provider=provider,
            settings=settings,
            document_ids=[uuid.uuid4()],
        )
        assert empty.hits == ()

        hit = await search_knowledge_base(
            session,
            query="q",
            knowledge_base_id=kb.id,
            provider=provider,
            settings=settings,
            document_ids=[document.id],
        )
        assert len(hit.hits) == 1


@pytest.mark.asyncio
async def test_cross_knowledge_base_isolation(
    session_factory: async_sessionmaker,
    settings: Settings,
) -> None:
    async with session_factory() as session:
        _u1, kb_a, _ = await _seed_kb_with_chunks(
            session,
            vectors=[("secret A", _unit_vector(0), {})],
        )
        _u2, kb_b, _ = await _seed_kb_with_chunks(
            session,
            vectors=[("secret B", _unit_vector(0), {})],
        )
        provider = FakeProvider(_unit_vector(0))
        result = await search_knowledge_base(
            session,
            query="secret",
            knowledge_base_id=kb_a.id,
            provider=provider,
            settings=settings,
            top_k=10,
        )
        assert all(hit.text == "secret A" for hit in result.hits)
        assert all(hit.text != "secret B" for hit in result.hits)
        other = await search_knowledge_base(
            session,
            query="secret",
            knowledge_base_id=kb_b.id,
            provider=provider,
            settings=settings,
        )
        assert all(hit.text == "secret B" for hit in other.hits)


@pytest.mark.asyncio
async def test_embedding_dimension_mismatch(
    session_factory: async_sessionmaker,
    settings: Settings,
) -> None:
    provider = FakeProvider([0.1, 0.2, 0.3])  # wrong dims
    async with session_factory() as session:
        with pytest.raises(EmbeddingDimensionError):
            await search_knowledge_base(
                session,
                query="hello",
                knowledge_base_id=uuid.uuid4(),
                provider=provider,
                settings=settings,
            )


@pytest.mark.asyncio
async def test_openai_api_failure_propagates(
    session_factory: async_sessionmaker,
    settings: Settings,
) -> None:
    provider = FakeProvider(error=RuntimeError("provider down"))
    async with session_factory() as session:
        with pytest.raises(RuntimeError, match="provider down"):
            await search_knowledge_base(
                session,
                query="hello",
                knowledge_base_id=uuid.uuid4(),
                provider=provider,
                settings=settings,
            )
