"""Document upload / list / get / delete routes (nested under knowledge bases)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.document import (
    DocumentListResponse,
    DocumentResponse,
    DocumentStatusResponse,
)
from app.services import document as document_service
from app.services.ingestion_queue import enqueue_document_ingestion
from app.services.upload_validation import UploadValidationError
from app.storage import get_storage
from app.storage.base import StorageBackend
from app.storage.exceptions import StorageError, StorageQuotaExceededError

router = APIRouter(
    prefix="/knowledge-bases/{knowledge_base_id}/documents",
    tags=["documents"],
)


def _not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Document not found",
    )


def _kb_not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Knowledge base not found",
    )


def get_storage_backend() -> StorageBackend:
    """FastAPI dependency — overridable in tests."""
    return get_storage()


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    knowledge_base_id: uuid.UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage_backend),
) -> DocumentResponse:
    """Upload a document into an owned knowledge base."""
    knowledge_base = await document_service.get_owned_knowledge_base_or_none(
        db,
        owner_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
    )
    if knowledge_base is None:
        raise _kb_not_found()

    # Early reject oversized Content-Length when the client declared it.
    content_length = file.size
    if content_length is not None and content_length > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="File exceeds maximum upload size",
        )
    if content_length == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Empty file",
        )

    try:
        document = await document_service.create_document_from_upload(
            db,
            knowledge_base=knowledge_base,
            filename=file.filename,
            content_type=file.content_type,
            file_obj=file.file,
            storage=storage,
            max_bytes=settings.max_upload_bytes,
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except StorageQuotaExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="File exceeds maximum upload size",
        ) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Storage failure",
        ) from exc

    # Non-blocking: Redis outages leave the document pending for later recovery.
    enqueue_document_ingestion(document.id)
    return DocumentResponse.model_validate(document)


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    knowledge_base_id: uuid.UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentListResponse:
    """List documents for an owned knowledge base (newest first)."""
    knowledge_base = await document_service.get_owned_knowledge_base_or_none(
        db,
        owner_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
    )
    if knowledge_base is None:
        raise _kb_not_found()

    items, total = await document_service.list_documents(
        db,
        knowledge_base_id=knowledge_base.id,
        skip=skip,
        limit=limit,
    )
    return DocumentListResponse(
        items=[DocumentResponse.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    """Fetch document metadata for an owned knowledge base."""
    knowledge_base = await document_service.get_owned_knowledge_base_or_none(
        db,
        owner_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
    )
    if knowledge_base is None:
        raise _not_found()

    document = await document_service.get_document_in_knowledge_base(
        db,
        knowledge_base_id=knowledge_base.id,
        document_id=document_id,
    )
    if document is None:
        raise _not_found()
    return DocumentResponse.model_validate(document)


@router.get("/{document_id}/status", response_model=DocumentStatusResponse)
async def get_document_status(
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentStatusResponse:
    """Return processing status for an owned knowledge-base document."""
    knowledge_base = await document_service.get_owned_knowledge_base_or_none(
        db,
        owner_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
    )
    if knowledge_base is None:
        raise _not_found()

    document = await document_service.get_document_in_knowledge_base(
        db,
        knowledge_base_id=knowledge_base.id,
        document_id=document_id,
    )
    if document is None:
        raise _not_found()
    return DocumentStatusResponse.model_validate(document)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_document(
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    storage: StorageBackend = Depends(get_storage_backend),
) -> None:
    """Delete document metadata and its stored file."""
    knowledge_base = await document_service.get_owned_knowledge_base_or_none(
        db,
        owner_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
    )
    if knowledge_base is None:
        raise _not_found()

    document = await document_service.get_document_in_knowledge_base(
        db,
        knowledge_base_id=knowledge_base.id,
        document_id=document_id,
    )
    if document is None:
        raise _not_found()

    await document_service.delete_document(db, document=document, storage=storage)
