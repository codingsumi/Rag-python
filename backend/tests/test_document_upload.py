"""HTTP tests for document upload / list / get / delete."""

from __future__ import annotations

import io
import uuid
import zipfile
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.constants import API_V1_PREFIX
from app.main import create_app
from app.storage import get_storage
from app.storage.local import LocalStorage


@pytest.fixture(autouse=True)
def _mock_ingestion_enqueue() -> Iterator[None]:
    """Avoid Redis during upload HTTP tests; ingestion covered separately."""
    with patch(
        "app.api.routes.documents.enqueue_document_ingestion",
        return_value="test-task-id",
    ):
        yield


AUTH = f"{API_V1_PREFIX}/auth"
KB = f"{API_V1_PREFIX}/knowledge-bases"


def _pdf_bytes(payload: bytes = b"hello pdf") -> bytes:
    return b"%PDF-1.4\n" + payload + b"\n%%EOF\n"


def _docx_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        # Empty archives start with EOCD (PK\x05\x06); a real DOCX has local headers.
        archive.writestr("[Content_Types].xml", "<Types></Types>")
    data = buffer.getvalue()
    assert data.startswith(b"PK\x03\x04")
    return data


def _txt_bytes(text: str = "hello text") -> bytes:
    return text.encode("utf-8")


def _md_bytes(text: str = "# Hello") -> bytes:
    return text.encode("utf-8")


@pytest.fixture
def storage_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "uploads"
    root.mkdir()
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(root))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("MAX_UPLOAD_BYTES", str(1024 * 1024))  # 1 MiB for tests
    get_settings.cache_clear()
    get_storage.cache_clear()
    yield root
    get_settings.cache_clear()
    get_storage.cache_clear()


@pytest.fixture
def client(storage_root: Path) -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


def _unique_email(prefix: str = "doc") -> str:
    return f"{prefix}.{uuid.uuid4().hex[:12]}@example.com"


def _auth_headers(client: TestClient, *, prefix: str = "user") -> dict[str, str]:
    email = _unique_email(prefix)
    password = "password12"
    client.post(f"{AUTH}/register", json={"email": email, "password": password})
    token = client.post(
        f"{AUTH}/login",
        json={"email": email, "password": password},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create_kb(client: TestClient, headers: dict[str, str], name: str = "Docs") -> str:
    response = client.post(KB, headers=headers, json={"name": name})
    assert response.status_code == 201
    return response.json()["id"]


def _docs_url(kb_id: str) -> str:
    return f"{KB}/{kb_id}/documents"


def _upload(
    client: TestClient,
    *,
    headers: dict[str, str],
    kb_id: str,
    filename: str,
    content: bytes,
    content_type: str,
) -> object:
    return client.post(
        _docs_url(kb_id),
        headers=headers,
        files={"file": (filename, content, content_type)},
    )


# --- Upload ---


def test_upload_pdf_success(client: TestClient, storage_root: Path) -> None:
    headers = _auth_headers(client, prefix="pdf")
    kb_id = _create_kb(client, headers)
    response = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="report.pdf",
        content=_pdf_bytes(),
        content_type="application/pdf",
    )
    assert response.status_code == 201
    payload = response.json()
    assert payload["filename"] == "report.pdf"
    assert payload["file_type"] == "application/pdf"
    assert payload["file_size"] > 0
    assert payload["status"] == "pending"
    assert payload["knowledge_base_id"] == kb_id
    assert "storage_path" not in payload
    assert any(storage_root.rglob("*.pdf"))


def test_upload_docx_success(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="docx")
    kb_id = _create_kb(client, headers)
    response = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="notes.docx",
        content=_docx_bytes(),
        content_type=(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
    )
    assert response.status_code == 201
    assert response.json()["filename"] == "notes.docx"


def test_upload_txt_success(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="txt")
    kb_id = _create_kb(client, headers)
    response = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="readme.txt",
        content=_txt_bytes(),
        content_type="text/plain",
    )
    assert response.status_code == 201


def test_upload_markdown_success(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="md")
    kb_id = _create_kb(client, headers)
    response = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="guide.md",
        content=_md_bytes(),
        content_type="text/markdown",
    )
    assert response.status_code == 201


def test_upload_rejects_empty_file(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="empty")
    kb_id = _create_kb(client, headers)
    response = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="empty.txt",
        content=b"",
        content_type="text/plain",
    )
    assert response.status_code == 422


def test_upload_rejects_unsupported_extension(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="ext")
    kb_id = _create_kb(client, headers)
    response = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="photo.png",
        content=b"\x89PNG\r\n\x1a\n" + b"x" * 20,
        content_type="image/png",
    )
    assert response.status_code == 415


def test_upload_rejects_mime_mismatch(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="mime")
    kb_id = _create_kb(client, headers)
    response = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="report.pdf",
        content=_pdf_bytes(),
        content_type="text/plain",
    )
    assert response.status_code == 415


def test_upload_rejects_invalid_pdf_signature(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="sig")
    kb_id = _create_kb(client, headers)
    response = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="fake.pdf",
        content=b"NOT A PDF FILE",
        content_type="application/pdf",
    )
    assert response.status_code == 415


def test_upload_rejects_oversized_file(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    storage_root: Path,
) -> None:
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "64")
    get_settings.cache_clear()
    get_storage.cache_clear()
    # Rebuild client so settings pick up the new limit.
    with TestClient(create_app()) as small_client:
        headers = _auth_headers(small_client, prefix="big")
        kb_id = _create_kb(small_client, headers)
        response = _upload(
            small_client,
            headers=headers,
            kb_id=kb_id,
            filename="big.txt",
            content=_txt_bytes("x" * 200),
            content_type="text/plain",
        )
        assert response.status_code == 413
    get_settings.cache_clear()
    get_storage.cache_clear()
    monkeypatch.setenv("MAX_UPLOAD_BYTES", str(1024 * 1024))
    get_settings.cache_clear()
    get_storage.cache_clear()


def test_upload_allows_duplicate_filenames(
    client: TestClient, storage_root: Path
) -> None:
    headers = _auth_headers(client, prefix="dup")
    kb_id = _create_kb(client, headers)
    first = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="same.txt",
        content=_txt_bytes("one"),
        content_type="text/plain",
    )
    second = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="same.txt",
        content=_txt_bytes("two"),
        content_type="text/plain",
    )
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
    stored = list(storage_root.rglob("*.txt"))
    assert len(stored) == 2


def test_upload_requires_authentication(client: TestClient) -> None:
    kb_id = str(uuid.uuid4())
    response = client.post(
        _docs_url(kb_id),
        files={"file": ("a.txt", _txt_bytes(), "text/plain")},
    )
    assert response.status_code == 401


def test_upload_to_other_users_kb_returns_404(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="ownera")
    headers_b = _auth_headers(client, prefix="ownerb")
    kb_a = _create_kb(client, headers_a, name="A")
    response = _upload(
        client,
        headers=headers_b,
        kb_id=kb_a,
        filename="steal.txt",
        content=_txt_bytes(),
        content_type="text/plain",
    )
    assert response.status_code == 404


# --- List / retrieve ---


def test_list_documents_for_owned_kb(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="list")
    kb_id = _create_kb(client, headers)
    _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="a.txt",
        content=_txt_bytes("a"),
        content_type="text/plain",
    )
    _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="b.md",
        content=_md_bytes(),
        content_type="text/markdown",
    )
    response = client.get(_docs_url(kb_id), headers=headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert len(payload["items"]) == 2
    # Newest first
    assert payload["items"][0]["filename"] == "b.md"


def test_list_documents_pagination(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="page")
    kb_id = _create_kb(client, headers)
    for index in range(5):
        _upload(
            client,
            headers=headers,
            kb_id=kb_id,
            filename=f"f{index}.txt",
            content=_txt_bytes(str(index)),
            content_type="text/plain",
        )
    response = client.get(f"{_docs_url(kb_id)}?skip=1&limit=2", headers=headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["skip"] == 1
    assert payload["limit"] == 2
    assert payload["total"] == 5
    assert len(payload["items"]) == 2


def test_list_empty_documents(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="emptykb")
    kb_id = _create_kb(client, headers)
    response = client.get(_docs_url(kb_id), headers=headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["items"] == []
    assert payload["total"] == 0


def test_get_document_metadata(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="get")
    kb_id = _create_kb(client, headers)
    created = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="meta.txt",
        content=_txt_bytes(),
        content_type="text/plain",
    ).json()
    response = client.get(f"{_docs_url(kb_id)}/{created['id']}", headers=headers)
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]
    assert "storage_path" not in response.json()


def test_get_missing_document_404(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="miss")
    kb_id = _create_kb(client, headers)
    response = client.get(f"{_docs_url(kb_id)}/{uuid.uuid4()}", headers=headers)
    assert response.status_code == 404


def test_get_other_users_document_404(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="geta")
    headers_b = _auth_headers(client, prefix="getb")
    kb_a = _create_kb(client, headers_a)
    doc = _upload(
        client,
        headers=headers_a,
        kb_id=kb_a,
        filename="private.txt",
        content=_txt_bytes(),
        content_type="text/plain",
    ).json()
    response = client.get(f"{_docs_url(kb_a)}/{doc['id']}", headers=headers_b)
    assert response.status_code == 404


def test_get_document_wrong_kb_404(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="wrongkb")
    kb_a = _create_kb(client, headers, name="A")
    kb_b = _create_kb(client, headers, name="B")
    doc = _upload(
        client,
        headers=headers,
        kb_id=kb_a,
        filename="a.txt",
        content=_txt_bytes(),
        content_type="text/plain",
    ).json()
    response = client.get(f"{_docs_url(kb_b)}/{doc['id']}", headers=headers)
    assert response.status_code == 404


# --- Deletion ---


def test_delete_document_removes_file_and_record(
    client: TestClient,
    storage_root: Path,
) -> None:
    headers = _auth_headers(client, prefix="del")
    kb_id = _create_kb(client, headers)
    created = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="gone.txt",
        content=_txt_bytes("delete me"),
        content_type="text/plain",
    ).json()
    assert list(storage_root.rglob("*.txt"))
    response = client.delete(f"{_docs_url(kb_id)}/{created['id']}", headers=headers)
    assert response.status_code == 204
    assert (
        client.get(f"{_docs_url(kb_id)}/{created['id']}", headers=headers).status_code
        == 404
    )
    assert list(storage_root.rglob("*.txt")) == []


def test_delete_missing_document_404(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="delmiss")
    kb_id = _create_kb(client, headers)
    response = client.delete(f"{_docs_url(kb_id)}/{uuid.uuid4()}", headers=headers)
    assert response.status_code == 404


def test_delete_other_users_document_404(
    client: TestClient, storage_root: Path
) -> None:
    headers_a = _auth_headers(client, prefix="dela")
    headers_b = _auth_headers(client, prefix="delb")
    kb_a = _create_kb(client, headers_a)
    doc = _upload(
        client,
        headers=headers_a,
        kb_id=kb_a,
        filename="keep.txt",
        content=_txt_bytes(),
        content_type="text/plain",
    ).json()
    response = client.delete(f"{_docs_url(kb_a)}/{doc['id']}", headers=headers_b)
    assert response.status_code == 404
    assert list(storage_root.rglob("*.txt"))


def test_delete_handles_missing_physical_file(
    client: TestClient,
    storage_root: Path,
) -> None:
    headers = _auth_headers(client, prefix="orphan")
    kb_id = _create_kb(client, headers)
    created = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="ghost.txt",
        content=_txt_bytes(),
        content_type="text/plain",
    ).json()
    for path in storage_root.rglob("*.txt"):
        path.unlink()
    response = client.delete(f"{_docs_url(kb_id)}/{created['id']}", headers=headers)
    assert response.status_code == 204
    assert (
        client.get(f"{_docs_url(kb_id)}/{created['id']}", headers=headers).status_code
        == 404
    )


# --- Failure handling ---


async def test_create_document_db_failure_removes_file(storage_root: Path) -> None:
    from app.models.knowledge_base import KnowledgeBase
    from app.services import document as document_service

    storage = LocalStorage(storage_root)
    kb = KnowledgeBase(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        name="Temp",
        description=None,
    )
    session = AsyncMock()
    session.commit = AsyncMock(side_effect=RuntimeError("db down"))
    session.rollback = AsyncMock()
    session.add = lambda *_args, **_kwargs: None

    with pytest.raises(RuntimeError):
        await document_service.create_document_from_upload(
            session,
            knowledge_base=kb,
            filename="fail.txt",
            content_type="text/plain",
            file_obj=io.BytesIO(_txt_bytes("persist?")),
            storage=storage,
            max_bytes=1024,
        )

    assert not any(path.is_file() for path in storage_root.rglob("*"))
    session.rollback.assert_awaited()


def test_storage_failure_does_not_create_db_record(storage_root: Path) -> None:
    from app.api.routes.documents import get_storage_backend
    from app.storage.exceptions import StorageError

    class BrokenStorage(LocalStorage):
        def save_stream(self, key: str, stream, *, max_bytes: int) -> int:
            raise StorageError("disk full")

    broken = BrokenStorage(storage_root)
    app = create_app()
    app.dependency_overrides[get_storage_backend] = lambda: broken
    with TestClient(app) as broken_client:
        email = _unique_email("storfail")
        password = "password12"
        broken_client.post(
            f"{AUTH}/register",
            json={"email": email, "password": password},
        )
        token = broken_client.post(
            f"{AUTH}/login",
            json={"email": email, "password": password},
        ).json()["access_token"]
        hdrs = {"Authorization": f"Bearer {token}"}
        kb = _create_kb(broken_client, hdrs)
        response = _upload(
            broken_client,
            headers=hdrs,
            kb_id=kb,
            filename="x.txt",
            content=_txt_bytes(),
            content_type="text/plain",
        )
        assert response.status_code == 500
        listed = broken_client.get(_docs_url(kb), headers=hdrs)
        assert listed.status_code == 200
        assert listed.json()["total"] == 0
        assert not any(path.is_file() for path in storage_root.rglob("*"))


def test_invalid_upload_leaves_no_orphaned_files(
    client: TestClient,
    storage_root: Path,
) -> None:
    headers = _auth_headers(client, prefix="orphanup")
    kb_id = _create_kb(client, headers)
    before = {p for p in storage_root.rglob("*") if p.is_file()}
    response = _upload(
        client,
        headers=headers,
        kb_id=kb_id,
        filename="bad.pdf",
        content=b"not-a-pdf",
        content_type="application/pdf",
    )
    assert response.status_code == 415
    after = {p for p in storage_root.rglob("*") if p.is_file()}
    assert after == before
