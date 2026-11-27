"""Integration tests for document chunk persistence (real Postgres + pgvector)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.session import create_db_engine, create_session_factory
from app.document_processing.models import (
    ExtractedSegment,
    ExtractionResult,
    TextChunk,
)
from app.embeddings.models import EmbeddedChunk
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.enums import DocumentStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.services.chunk_persistence import (
    DocumentAssociationError,
    DocumentNotFoundError,
    replace_document_chunks,
)
from app.services.document_ingestion import process_document_chunks


@pytest.fixture
def settings() -> Settings:
    return Settings(
        app_env="test",
        debug=False,
        log_level="WARNING",
        openai_api_key="sk-test",
        embedding_dimensions=1536,
        embedding_batch_size=50,
        chunk_size=100,
        chunk_overlap=10,
        chunk_min_size=10,
    )


@pytest.fixture
async def session_factory(settings: Settings) -> AsyncIterator[async_sessionmaker]:
    engine = create_db_engine(settings)
    factory = create_session_factory(engine)
    yield factory
    await engine.dispose()


async def _seed_document(
    session: AsyncSession,
    *,
    owner_email: str | None = None,
) -> tuple[User, KnowledgeBase, Document]:
    email = owner_email or f"embed.{uuid.uuid4().hex[:10]}@example.com"
    user = User(email=email, hashed_password="x" * 60, is_active=True)
    session.add(user)
    await session.flush()
    kb = KnowledgeBase(user_id=user.id, name="KB", description=None)
    session.add(kb)
    await session.flush()
    document = Document(
        knowledge_base_id=kb.id,
        filename="notes.txt",
        file_type="text/plain",
        file_size=12,
        storage_path=f"{kb.id}/{uuid.uuid4()}.txt",
        status=DocumentStatus.PENDING,
    )
    session.add(document)
    await session.commit()
    await session.refresh(user)
    await session.refresh(kb)
    await session.refresh(document)
    return user, kb, document


def _embedded(
    index: int,
    text: str,
    *,
    page_number: int | None = None,
    page_numbers: tuple[int, ...] = (),
    section_indexes: tuple[int, ...] = (0,),
    dims: int = 1536,
) -> EmbeddedChunk:
    vector = [float((index + 1) % 5) for _ in range(dims)]
    chunk = TextChunk(
        chunk_index=index,
        text=text,
        start_char=index * 10,
        end_char=index * 10 + len(text),
        source_filename="notes.txt",
        source_format="txt",
        page_number=page_number,
        page_numbers=page_numbers,
        section_indexes=section_indexes,
        metadata={"chunker": "character"},
    )
    return EmbeddedChunk(chunk=chunk, embedding=vector)


@pytest.mark.asyncio
async def test_successful_insert_and_metadata(
    session_factory: async_sessionmaker,
    settings: Settings,
) -> None:
    async with session_factory() as session:
        user, kb, document = await _seed_document(session)
        items = [
            _embedded(
                0, "first chunk", page_number=1, page_numbers=(1,), section_indexes=(0,)
            ),
            _embedded(1, "second chunk", page_numbers=(1, 2), section_indexes=(1, 2)),
        ]
        stats = await replace_document_chunks(
            session,
            document_id=document.id,
            embedded_chunks=items,
            knowledge_base_id=kb.id,
            owner_id=user.id,
            settings=settings,
        )
        assert stats.chunks_written == 2
        assert stats.chunks_deleted == 0

        rows = (
            (
                await session.execute(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == document.id)
                    .order_by(DocumentChunk.chunk_index)
                )
            )
            .scalars()
            .all()
        )
        assert [row.chunk_index for row in rows] == [0, 1]
        assert rows[0].content == "first chunk"
        assert rows[0].page_number == 1
        assert len(rows[0].embedding) == 1536
        assert rows[0].chunk_metadata["source_filename"] == "notes.txt"
        assert rows[0].chunk_metadata["start_char"] == 0
        assert rows[0].chunk_metadata["section_indexes"] == [0]
        assert rows[1].page_number is None
        assert rows[1].chunk_metadata["page_numbers"] == [1, 2]


@pytest.mark.asyncio
async def test_reprocessing_replaces_without_duplicates(
    session_factory: async_sessionmaker,
    settings: Settings,
) -> None:
    async with session_factory() as session:
        user, kb, document = await _seed_document(session)
        await replace_document_chunks(
            session,
            document_id=document.id,
            embedded_chunks=[_embedded(0, "old-a"), _embedded(1, "old-b")],
            owner_id=user.id,
            settings=settings,
        )
        stats = await replace_document_chunks(
            session,
            document_id=document.id,
            embedded_chunks=[_embedded(0, "new-only")],
            knowledge_base_id=kb.id,
            owner_id=user.id,
            settings=settings,
        )
        assert stats.chunks_deleted == 2
        assert stats.chunks_written == 1
        count = await session.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.document_id == document.id)
        )
        assert count == 1
        row = (
            await session.execute(
                select(DocumentChunk).where(DocumentChunk.document_id == document.id)
            )
        ).scalar_one()
        assert row.content == "new-only"
        assert row.chunk_index == 0


@pytest.mark.asyncio
async def test_embedding_failure_preserves_existing_chunks(
    session_factory: async_sessionmaker,
    settings: Settings,
) -> None:
    async with session_factory() as session:
        user, kb, document = await _seed_document(session)
        await replace_document_chunks(
            session,
            document_id=document.id,
            embedded_chunks=[_embedded(0, "keep-me")],
            owner_id=user.id,
            settings=settings,
        )

        class FailingProvider:
            async def embed_texts(self, texts):
                raise RuntimeError("provider down")

            async def aclose(self) -> None:
                return None

        extraction = ExtractionResult(
            text="new text that would replace",
            segments=(
                ExtractedSegment(text="new text that would replace", section_index=0),
            ),
            source_filename="notes.txt",
            file_format="txt",
        )
        with pytest.raises(RuntimeError):
            await process_document_chunks(
                session,
                document_id=document.id,
                extraction=extraction,
                provider=FailingProvider(),
                settings=settings,
                knowledge_base_id=kb.id,
                owner_id=user.id,
            )

        row = (
            await session.execute(
                select(DocumentChunk).where(DocumentChunk.document_id == document.id)
            )
        ).scalar_one()
        assert row.content == "keep-me"


@pytest.mark.asyncio
async def test_database_failure_rolls_back_replacement(
    session_factory: async_sessionmaker,
    settings: Settings,
) -> None:
    async with session_factory() as session:
        user, _kb, document = await _seed_document(session)
        await replace_document_chunks(
            session,
            document_id=document.id,
            embedded_chunks=[_embedded(0, "original")],
            owner_id=user.id,
            settings=settings,
        )

        # Force commit failure after delete+add by patching commit.
        session.commit = AsyncMock(side_effect=RuntimeError("db write failed"))  # type: ignore[method-assign]
        with pytest.raises(RuntimeError):
            await replace_document_chunks(
                session,
                document_id=document.id,
                embedded_chunks=[_embedded(0, "should-not-stick")],
                owner_id=user.id,
                settings=settings,
            )

    # New session to observe committed state after rollback of failed txn.
    async with session_factory() as session:
        # The failed call may have left the session dirty; original rows from
        # first successful commit should still be the only committed data.
        # Because commit was mocked after delete executed in-memory, we need a
        # fresh connection — uncommitted deletes are rolled back on close.
        rows = (
            (
                await session.execute(
                    select(DocumentChunk).where(
                        DocumentChunk.document_id == document.id
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 1
        assert rows[0].content == "original"


@pytest.mark.asyncio
async def test_missing_document_and_cross_owner(
    session_factory: async_sessionmaker,
    settings: Settings,
) -> None:
    async with session_factory() as session:
        user_a, kb_a, document = await _seed_document(
            session, owner_email=f"a.{uuid.uuid4().hex[:8]}@example.com"
        )
        user_b, _kb_b, _ = await _seed_document(
            session, owner_email=f"b.{uuid.uuid4().hex[:8]}@example.com"
        )

        with pytest.raises(DocumentNotFoundError):
            await replace_document_chunks(
                session,
                document_id=uuid.uuid4(),
                embedded_chunks=[_embedded(0, "x")],
                settings=settings,
            )

        with pytest.raises(DocumentAssociationError):
            await replace_document_chunks(
                session,
                document_id=document.id,
                embedded_chunks=[_embedded(0, "x")],
                knowledge_base_id=kb_a.id,
                owner_id=user_b.id,
                settings=settings,
            )

        # Wrong KB for the document
        with pytest.raises(DocumentAssociationError):
            await replace_document_chunks(
                session,
                document_id=document.id,
                embedded_chunks=[_embedded(0, "x")],
                knowledge_base_id=uuid.uuid4(),
                owner_id=user_a.id,
                settings=settings,
            )


@pytest.mark.asyncio
async def test_pipeline_with_mocked_openai(
    session_factory: async_sessionmaker,
    settings: Settings,
) -> None:
    async with session_factory() as session:
        user, kb, document = await _seed_document(session)
        extraction = ExtractionResult(
            text="Alpha sentence. " * 20 + "Beta sentence. " * 20,
            segments=(
                ExtractedSegment(
                    text="Alpha sentence. " * 20 + "Beta sentence. " * 20,
                    section_index=0,
                    kind="block",
                ),
            ),
            source_filename="notes.txt",
            file_format="txt",
        )

        class FakeProvider:
            async def embed_texts(self, texts):
                return [[float(i % 3) for i in range(1536)] for _ in texts]

            async def aclose(self) -> None:
                return None

        result = await process_document_chunks(
            session,
            document_id=document.id,
            extraction=extraction,
            provider=FakeProvider(),
            settings=settings,
            knowledge_base_id=kb.id,
            owner_id=user.id,
        )
        assert result.chunk_count >= 1
        rows = (
            (
                await session.execute(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == document.id)
                    .order_by(DocumentChunk.chunk_index)
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == result.chunk_count
        assert all(len(row.embedding) == 1536 for row in rows)
        # Round-trip a vector value
        assert isinstance(rows[0].embedding[0], float)
