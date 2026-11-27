"""Document upload / list / get / delete (owner KB scoped)."""

from __future__ import annotations

import uuid
from typing import BinaryIO

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.enums import DocumentStatus
from app.models.knowledge_base import KnowledgeBase
from app.services import knowledge_base as kb_service
from app.services.upload_validation import (
    EmptyUploadError,
    ValidatedUpload,
    validate_file_signature,
    validate_upload_metadata,
)
from app.storage.base import StorageBackend
from app.storage.exceptions import StorageError, StorageQuotaExceededError


class PrefixedStream:
    """Binary stream that prepends already-read header bytes."""

    def __init__(self, prefix: bytes, rest: BinaryIO) -> None:
        self._prefix = prefix
        self._rest = rest
        self._prefix_pos = 0

    def read(self, size: int = -1) -> bytes:
        if size == 0:
            return b""
        chunks: list[bytes] = []
        remaining = size if size > 0 else None

        if self._prefix_pos < len(self._prefix):
            available = self._prefix[self._prefix_pos :]
            if remaining is None:
                chunks.append(available)
                self._prefix_pos = len(self._prefix)
            else:
                take = available[:remaining]
                chunks.append(take)
                self._prefix_pos += len(take)
                remaining -= len(take)

        if remaining is None:
            chunks.append(self._rest.read())
        elif remaining > 0:
            chunks.append(self._rest.read(remaining))

        return b"".join(chunks)


def build_storage_key(*, knowledge_base_id: uuid.UUID, extension: str) -> str:
    """UUID-based relative key — never derived from the original filename."""
    object_id = uuid.uuid4()
    return f"{knowledge_base_id}/{object_id}{extension}"


async def get_owned_knowledge_base_or_none(
    session: AsyncSession,
    *,
    owner_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
) -> KnowledgeBase | None:
    return await kb_service.get_owned_knowledge_base(
        session,
        owner_id=owner_id,
        knowledge_base_id=knowledge_base_id,
    )


async def create_document_from_upload(
    session: AsyncSession,
    *,
    knowledge_base: KnowledgeBase,
    filename: str | None,
    content_type: str | None,
    file_obj: BinaryIO,
    storage: StorageBackend,
    max_bytes: int,
) -> Document:
    """Validate, store, and persist a document. Cleans up on DB failure."""
    meta: ValidatedUpload = validate_upload_metadata(
        filename=filename,
        content_type=content_type,
    )

    header = file_obj.read(1024)
    if not header:
        raise EmptyUploadError
    validate_file_signature(extension=meta.extension, header=header)

    storage_key = build_storage_key(
        knowledge_base_id=knowledge_base.id,
        extension=meta.extension,
    )
    stream = PrefixedStream(header, file_obj)

    try:
        size = storage.save_stream(storage_key, stream, max_bytes=max_bytes)
    except StorageQuotaExceededError:
        raise
    except StorageError as exc:
        if str(exc) == "Empty file":
            raise EmptyUploadError from exc
        raise

    document = Document(
        knowledge_base_id=knowledge_base.id,
        filename=meta.safe_filename,
        file_type=meta.content_type,
        file_size=size,
        storage_path=storage_key,
        status=DocumentStatus.PENDING,
    )
    session.add(document)
    try:
        await session.commit()
        await session.refresh(document)
    except Exception:
        await session.rollback()
        storage.delete(storage_key)
        raise

    return document


async def list_documents(
    session: AsyncSession,
    *,
    knowledge_base_id: uuid.UUID,
    skip: int = 0,
    limit: int = 20,
) -> tuple[list[Document], int]:
    """List documents for a KB, newest first."""
    total = await session.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.knowledge_base_id == knowledge_base_id)
    )
    result = await session.execute(
        select(Document)
        .where(Document.knowledge_base_id == knowledge_base_id)
        .order_by(Document.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    return list(result.scalars().all()), int(total or 0)


async def get_document_in_knowledge_base(
    session: AsyncSession,
    *,
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
) -> Document | None:
    """Return a document only if it belongs to the given knowledge base."""
    result = await session.execute(
        select(Document).where(
            Document.id == document_id,
            Document.knowledge_base_id == knowledge_base_id,
        )
    )
    return result.scalar_one_or_none()


async def delete_document(
    session: AsyncSession,
    *,
    document: Document,
    storage: StorageBackend,
) -> None:
    """Delete DB row first, then best-effort remove the stored object.

    Ordering preference: avoid leaving a DB record that points at a deleted
    file. If storage delete fails after commit, the orphaned blob is safer
    than a dangling metadata pointer (storage can be swept later).
    Missing physical files are ignored.
    """
    storage_key = document.storage_path
    await session.delete(document)
    await session.commit()
    storage.delete(storage_key)
