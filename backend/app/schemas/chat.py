"""Pydantic schemas for chat sessions and messages."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ChatMessageRole


def _normalize_title(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("title cannot be empty")
    return cleaned


class ChatSessionCreate(BaseModel):
    """Create a chat session for an owned Knowledge Base."""

    knowledge_base_id: uuid.UUID
    title: str = Field(default="New chat", min_length=1, max_length=255)

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value: str) -> str:
        return _normalize_title(value)


class ChatSessionResponse(BaseModel):
    """Public chat-session representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ChatSessionListResponse(BaseModel):
    """Paginated list of chat sessions."""

    items: list[ChatSessionResponse]
    total: int
    skip: int
    limit: int


class CitationResponse(BaseModel):
    """Citation persisted from a grounded RAG answer."""

    document_id: uuid.UUID
    chunk_id: uuid.UUID
    chunk_index: int
    source_filename: str | None = None
    source_format: str | None = None
    page_number: int | None = None
    page_numbers: list[int] = Field(default_factory=list)
    section_indexes: list[int] = Field(default_factory=list)
    start_char: int | None = None
    end_char: int | None = None


class TokenUsageResponse(BaseModel):
    """Optional token usage from the chat provider."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class ChatMessageResponse(BaseModel):
    """Public chat-message representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    role: ChatMessageRole
    content: str
    citations: list[CitationResponse] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    @classmethod
    def from_orm_message(cls, message: Any) -> ChatMessageResponse:
        """Map ORM message including renamed metadata column."""
        raw_citations = message.citations or []
        citations = [CitationResponse.model_validate(item) for item in raw_citations]
        return cls(
            id=message.id,
            session_id=message.session_id,
            role=message.role,
            content=message.content,
            citations=citations,
            metadata=dict(message.message_metadata or {}),
            created_at=message.created_at,
        )


class ChatMessageListResponse(BaseModel):
    """Paginated messages within a session."""

    items: list[ChatMessageResponse]
    total: int
    skip: int
    limit: int


class ChatSessionDetailResponse(BaseModel):
    """Session plus a page of messages."""

    session: ChatSessionResponse
    messages: ChatMessageListResponse


class ChatMessageCreate(BaseModel):
    """Submit a user question into a chat session."""

    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("content cannot be empty")
        return cleaned


class ChatMessageExchangeResponse(BaseModel):
    """User turn plus grounded assistant reply."""

    user_message: ChatMessageResponse
    assistant_message: ChatMessageResponse
