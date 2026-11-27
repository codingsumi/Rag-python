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
    created_at: datetime
    updated_at: datetime
    # storage_path is intentionally omitted from API responses.


class DocumentListResponse(BaseModel):
    """Paginated list of documents."""

    items: list[DocumentResponse]
    total: int
    skip: int
    limit: int
