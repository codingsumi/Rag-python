"""Domain enumerations for ORM models."""

from enum import StrEnum


class DocumentStatus(StrEnum):
    """Processing lifecycle for an uploaded document."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ChatMessageRole(StrEnum):
    """Speaker role for a persisted chat message."""

    USER = "user"
    ASSISTANT = "assistant"
