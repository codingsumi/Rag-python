"""Background ingestion worker / status API tests (mocked embeddings)."""

from __future__ import annotations

import io
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.constants import API_V1_PREFIX
from app.db.session import create_db_engine, create_session_factory
from app.document_processing.exceptions import ExtractionError
from app.document_processing.models import ExtractedSegment, ExtractionResult
from app.embeddings.exceptions import (
    EmbeddingAuthenticationError,
    EmbeddingRateLimitError,
)
from app.main import create_app
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.enums import DocumentStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.services.ingestion_queue import enqueue_document_ingestion
from app.services.ingestion_runner import (
    IngestionPermanentError,
    IngestionRetryableError,
    IngestionSkipped,
    claim_document_for_processing,
    run_document_ingestion,
)
from app.storage import get_storage
from app.storage.local import LocalStorage

AUTH = f"{API_V1_PREFIX}/auth"
KB = f"{API_V1_PREFIX}/knowledge-bases"


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "app_env": "test",
        "debug": False,
        "log_level": "WARNING",
        "openai_api_key": "sk-test",
        # Must match VECTOR(1536) column for real DB persistence tests.
        "embedding_dimensions": 1536,
        "embedding_batch_size": 10,
        "celery_task_always_eager": True,
        "ingestion_max_retries": 2,
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


class FakeProvider:
    def __init__(
        self,
        *,
        dims: int = 1536,
        error: Exception | None = None,
    ) -> None:
        self.dims = dims
        self.error = error
        self.calls = 0

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return [
            [float((i + j) % 7) for j in range(self.dims)] for i, _ in enumerate(texts)
        ]

    async def aclose(self) -> None:
        return None


@pytest.fixture
def storage_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "uploads"
    root.mkdir()
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(root))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    get_settings.cache_clear()
    get_storage.cache_clear()
    yield root
    get_settings.cache_clear()
    get_storage.cache_clear()


@pytest.fixture
def client(storage_root: Path) -> Iterator[TestClient]:
    with (
        patch(
            "app.api.routes.documents.enqueue_document_ingestion",
            return_value="queued-task",
        ) as mocked,
        TestClient(create_app()) as test_client,
    ):
        test_client.enqueue_mock = mocked  # type: ignore[attr-defined]
        yield test_client


@pytest.fixture
async def session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    settings = _settings()
    engine = create_db_engine(settings)
    factory = create_session_factory(engine)
    yield factory
    await engine.dispose()


def _auth_headers(client: TestClient, *, prefix: str = "ing") -> dict[str, str]:
    email = f"{prefix}.{uuid.uuid4().hex[:10]}@example.com"
    password = "password12"
    client.post(f"{AUTH}/register", json={"email": email, "password": password})
    token = client.post(
        f"{AUTH}/login",
        json={"email": email, "password": password},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _extraction(text: str = "Warranty lasts 24 months.") -> ExtractionResult:
    return ExtractionResult(
        text=text,
        segments=(
            ExtractedSegment(
                text=text,
                page_number=1,
                section_index=0,
                kind="paragraph",
            ),
        ),
        source_filename="guide.txt",
        file_format="txt",
        metadata={},
    )


async def _seed_document(
    session: AsyncSession,
    *,
    storage: LocalStorage,
    content: bytes = b"Warranty lasts 24 months.",
    status: DocumentStatus = DocumentStatus.PENDING,
) -> tuple[User, KnowledgeBase, Document]:
    user = User(
        email=f"ing.{uuid.uuid4().hex[:10]}@example.com",
        hashed_password="x" * 60,
        is_active=True,
    )
    session.add(user)
    await session.flush()
    kb = KnowledgeBase(user_id=user.id, name="Ingest KB", description=None)
    session.add(kb)
    await session.flush()
    key = f"{kb.id}/{uuid.uuid4()}.txt"
    storage.save_stream(key, io.BytesIO(content), max_bytes=1024 * 1024)
    document = Document(
        knowledge_base_id=kb.id,
        filename="guide.txt",
        file_type="text/plain",
        file_size=len(content),
        storage_path=key,
        status=status,
    )
    session.add(document)
    await session.commit()
    await session.refresh(document)
    await session.refresh(user)
    await session.refresh(kb)
    return user, kb, document


def test_upload_enqueues_ingestion(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="enq")
    kb_id = client.post(KB, headers=headers, json={"name": "KB"}).json()["id"]
    response = client.post(
        f"{KB}/{kb_id}/documents",
        headers=headers,
        files={"file": ("note.txt", b"hello queue", "text/plain")},
    )
    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    client.enqueue_mock.assert_called_once()  # type: ignore[attr-defined]
    called_id = client.enqueue_mock.call_args.args[0]  # type: ignore[attr-defined]
    assert str(called_id) == response.json()["id"]


def test_status_endpoint_and_cross_user_404(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="stata")
    headers_b = _auth_headers(client, prefix="statb")
    kb_id = client.post(KB, headers=headers_a, json={"name": "KB"}).json()["id"]
    doc_id = client.post(
        f"{KB}/{kb_id}/documents",
        headers=headers_a,
        files={"file": ("note.txt", b"hello", "text/plain")},
    ).json()["id"]

    status = client.get(f"{KB}/{kb_id}/documents/{doc_id}/status", headers=headers_a)
    assert status.status_code == 200
    payload = status.json()
    assert payload["status"] == "pending"
    assert payload["processing_attempts"] == 0
    assert "error_message" in payload

    denied = client.get(f"{KB}/{kb_id}/documents/{doc_id}/status", headers=headers_b)
    assert denied.status_code == 404


def test_enqueue_returns_none_when_broker_fails() -> None:
    with patch(
        "app.workers.tasks.ingestion.ingest_document.delay",
        side_effect=ConnectionError("redis down"),
    ):
        assert enqueue_document_ingestion(uuid.uuid4()) is None


@pytest.mark.asyncio
async def test_claim_and_successful_ingestion(
    session_factory: async_sessionmaker[AsyncSession],
    storage_root: Path,
) -> None:
    storage = LocalStorage(str(storage_root))
    settings = _settings(local_storage_dir=str(storage_root))
    provider = FakeProvider()

    async with session_factory() as session:
        _user, _kb, document = await _seed_document(session, storage=storage)

    with (
        patch(
            "app.services.ingestion_runner.extract_stored_document",
            return_value=_extraction(),
        ),
        patch(
            "app.services.ingestion_runner.create_embedding_provider",
            return_value=provider,
        ),
        patch(
            "app.services.ingestion_runner.get_storage",
            return_value=storage,
        ),
    ):
        async with session_factory() as session:
            await run_document_ingestion(
                session,
                document_id=document.id,
                settings=settings,
            )

    async with session_factory() as session:
        refreshed = await session.get(Document, document.id)
        assert refreshed is not None
        assert refreshed.status == DocumentStatus.COMPLETED
        assert refreshed.processing_attempts == 1
        assert refreshed.processing_started_at is not None
        assert refreshed.processing_completed_at is not None
        assert refreshed.error_message is None
        chunks = (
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
        assert len(chunks) >= 1


@pytest.mark.asyncio
async def test_duplicate_claim_skips_second_run(
    session_factory: async_sessionmaker[AsyncSession],
    storage_root: Path,
) -> None:
    storage = LocalStorage(str(storage_root))
    async with session_factory() as session:
        _user, _kb, document = await _seed_document(session, storage=storage)

    async with session_factory() as session:
        first = await claim_document_for_processing(session, document_id=document.id)
        assert first is not None
        assert first.status == DocumentStatus.PROCESSING
        second = await claim_document_for_processing(session, document_id=document.id)
        assert second is None


@pytest.mark.asyncio
async def test_completed_document_skipped_on_rerun(
    session_factory: async_sessionmaker[AsyncSession],
    storage_root: Path,
) -> None:
    storage = LocalStorage(str(storage_root))
    settings = _settings(local_storage_dir=str(storage_root))
    async with session_factory() as session:
        _user, _kb, document = await _seed_document(
            session,
            storage=storage,
            status=DocumentStatus.COMPLETED,
        )

    with pytest.raises(IngestionSkipped):
        async with session_factory() as session:
            await run_document_ingestion(
                session,
                document_id=document.id,
                settings=settings,
            )


@pytest.mark.asyncio
async def test_missing_document_skipped(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    with pytest.raises(IngestionSkipped):
        async with session_factory() as session:
            await run_document_ingestion(
                session,
                document_id=uuid.uuid4(),
                settings=_settings(),
            )


@pytest.mark.asyncio
async def test_extraction_failure_marks_failed(
    session_factory: async_sessionmaker[AsyncSession],
    storage_root: Path,
) -> None:
    storage = LocalStorage(str(storage_root))
    settings = _settings(local_storage_dir=str(storage_root))
    async with session_factory() as session:
        _user, _kb, document = await _seed_document(session, storage=storage)

    with (
        patch(
            "app.services.ingestion_runner.extract_stored_document",
            side_effect=ExtractionError("bad extract"),
        ),
        patch(
            "app.services.ingestion_runner.create_embedding_provider",
            return_value=FakeProvider(),
        ),
        patch("app.services.ingestion_runner.get_storage", return_value=storage),
        pytest.raises(IngestionPermanentError),
    ):
        async with session_factory() as session:
            await run_document_ingestion(
                session,
                document_id=document.id,
                settings=settings,
            )

    async with session_factory() as session:
        refreshed = await session.get(Document, document.id)
        assert refreshed is not None
        assert refreshed.status == DocumentStatus.FAILED
        assert refreshed.error_message == "Document text extraction failed"
        assert refreshed.processing_completed_at is not None


@pytest.mark.asyncio
async def test_retryable_embedding_error_resets_pending(
    session_factory: async_sessionmaker[AsyncSession],
    storage_root: Path,
) -> None:
    storage = LocalStorage(str(storage_root))
    settings = _settings(local_storage_dir=str(storage_root))
    provider = FakeProvider(error=EmbeddingRateLimitError("rate"))

    async with session_factory() as session:
        _user, _kb, document = await _seed_document(session, storage=storage)

    with (
        patch(
            "app.services.ingestion_runner.extract_stored_document",
            return_value=_extraction(),
        ),
        patch(
            "app.services.ingestion_runner.create_embedding_provider",
            return_value=provider,
        ),
        patch("app.services.ingestion_runner.get_storage", return_value=storage),
        pytest.raises(IngestionRetryableError),
    ):
        async with session_factory() as session:
            await run_document_ingestion(
                session,
                document_id=document.id,
                settings=settings,
            )

    async with session_factory() as session:
        refreshed = await session.get(Document, document.id)
        assert refreshed is not None
        assert refreshed.status == DocumentStatus.PENDING
        assert refreshed.processing_attempts == 1


@pytest.mark.asyncio
async def test_auth_embedding_error_is_permanent(
    session_factory: async_sessionmaker[AsyncSession],
    storage_root: Path,
) -> None:
    storage = LocalStorage(str(storage_root))
    settings = _settings(local_storage_dir=str(storage_root))
    provider = FakeProvider(error=EmbeddingAuthenticationError("bad key"))

    async with session_factory() as session:
        _user, _kb, document = await _seed_document(session, storage=storage)

    with (
        patch(
            "app.services.ingestion_runner.extract_stored_document",
            return_value=_extraction(),
        ),
        patch(
            "app.services.ingestion_runner.create_embedding_provider",
            return_value=provider,
        ),
        patch("app.services.ingestion_runner.get_storage", return_value=storage),
        pytest.raises(IngestionPermanentError),
    ):
        async with session_factory() as session:
            await run_document_ingestion(
                session,
                document_id=document.id,
                settings=settings,
            )

    async with session_factory() as session:
        refreshed = await session.get(Document, document.id)
        assert refreshed is not None
        assert refreshed.status == DocumentStatus.FAILED


@pytest.mark.asyncio
async def test_deleted_document_during_processing_is_skipped(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    with (
        patch(
            "app.services.ingestion_runner.claim_document_for_processing",
            return_value=None,
        ),
        pytest.raises(IngestionSkipped),
    ):
        async with session_factory() as session:
            await run_document_ingestion(
                session,
                document_id=uuid.uuid4(),
                settings=_settings(),
            )


def test_celery_task_skips_invalid_uuid() -> None:
    from app.workers.tasks.ingestion import ingest_document

    assert ingest_document.run("not-a-uuid") == "invalid_id"


def test_celery_task_returns_completed() -> None:
    from app.workers.tasks.ingestion import ingest_document

    def _run(coro: object) -> str:
        close = getattr(coro, "close", None)
        if close is not None:
            close()
        return "completed"

    with patch("app.workers.tasks.ingestion.asyncio.run", side_effect=_run):
        assert ingest_document.run(str(uuid.uuid4())) == "completed"


def test_celery_task_permanent_failure() -> None:
    from app.workers.tasks.ingestion import ingest_document

    def _run(coro: object) -> str:
        close = getattr(coro, "close", None)
        if close is not None:
            close()
        raise IngestionPermanentError("Document text extraction failed")

    with patch("app.workers.tasks.ingestion.asyncio.run", side_effect=_run):
        assert ingest_document.run(str(uuid.uuid4())) == "failed"
