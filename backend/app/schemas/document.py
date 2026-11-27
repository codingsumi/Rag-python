"""Pydantic schemas for document metadata (upload/list/get)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import DocumentStatus


class DocumentResponse(BaseModel):
    """Public document metadata — never exposes absolute filesystem paths."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    knowledge_base_id: uuid.UUID
    filename: str
    file_type: str = Field(description="Declared/normalized MIME type")
    file_size: int
    status: DocumentStatus
    error_message: str | None = None
    processing_started_at: datetime | None = None
    processing_completed_at: datetime | None = None
    processing_attempts: int = 0
    created_at: datetime
    updated_at: datetime
    # storage_path is intentionally omitted from API responses.


class DocumentListResponse(BaseModel):
    """Paginated list of documents."""

    items: list[DocumentResponse]
    total: int
    skip: int
    limit: int


class DocumentStatusResponse(BaseModel):
    """Processing status view for polling clients."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    knowledge_base_id: uuid.UUID
    status: DocumentStatus
    error_message: str | None = None
    processing_started_at: datetime | None = None
    processing_completed_at: datetime | None = None
    processing_attempts: int = 0
    updated_at: datetime
