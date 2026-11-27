"""Tests for SQLAlchemy model metadata, relationships, and embedding config."""

from pgvector.sqlalchemy import Vector
from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.core.config import Settings
from app.core.constants import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_DISTANCE_METRIC,
    EMBEDDING_MODEL,
    EMBEDDING_PROVIDER,
)
from app.db.base import Base
from app.models import (
    ChatMessage,
    ChatMessageRole,
    ChatSession,
    Document,
    DocumentChunk,
    DocumentStatus,
    KnowledgeBase,
    User,
)


def test_embedding_constants_match_openai_small() -> None:
    assert EMBEDDING_PROVIDER == "openai"
    assert EMBEDDING_MODEL == "text-embedding-3-small"
    assert EMBEDDING_DIMENSIONS == 1536
    assert EMBEDDING_DISTANCE_METRIC == "cosine"


def test_settings_embedding_defaults_align_with_constants() -> None:
    settings = Settings()
    assert settings.embedding_provider == EMBEDDING_PROVIDER
    assert settings.embedding_model == EMBEDDING_MODEL
    assert settings.embedding_dimensions == EMBEDDING_DIMENSIONS
    assert settings.embedding_distance_metric == EMBEDDING_DISTANCE_METRIC


def test_all_core_tables_registered_on_base_metadata() -> None:
    assert {
        "users",
        "knowledge_bases",
        "documents",
        "document_chunks",
        "chat_sessions",
        "chat_messages",
    } <= set(Base.metadata.tables)


def test_user_email_unique_and_indexed() -> None:
    email = User.__table__.c.email
    assert email.unique is True
    assert any(index.unique for index in User.__table__.indexes)


def test_foreign_keys_and_cascades() -> None:
    kb_fk = next(iter(KnowledgeBase.__table__.c.user_id.foreign_keys))
    assert kb_fk.column.table.name == "users"
    assert kb_fk.ondelete == "CASCADE"

    doc_fk = next(iter(Document.__table__.c.knowledge_base_id.foreign_keys))
    assert doc_fk.column.table.name == "knowledge_bases"
    assert doc_fk.ondelete == "CASCADE"

    chunk_fk = next(iter(DocumentChunk.__table__.c.document_id.foreign_keys))
    assert chunk_fk.column.table.name == "documents"
    assert chunk_fk.ondelete == "CASCADE"

    session_user_fk = next(iter(ChatSession.__table__.c.user_id.foreign_keys))
    assert session_user_fk.column.table.name == "users"
    assert session_user_fk.ondelete == "CASCADE"

    session_kb_fk = next(iter(ChatSession.__table__.c.knowledge_base_id.foreign_keys))
    assert session_kb_fk.column.table.name == "knowledge_bases"
    assert session_kb_fk.ondelete == "CASCADE"

    message_fk = next(iter(ChatMessage.__table__.c.session_id.foreign_keys))
    assert message_fk.column.table.name == "chat_sessions"
    assert message_fk.ondelete == "CASCADE"


def test_chat_message_role_and_jsonb() -> None:
    assert ChatMessageRole.USER.value == "user"
    assert ChatMessageRole.ASSISTANT.value == "assistant"
    assert isinstance(ChatMessage.__table__.c.citations.type, JSONB)
    assert isinstance(ChatMessage.__table__.c.metadata.type, JSONB)


def test_document_chunk_unique_constraint_and_vector() -> None:
    constraint_names = {
        constraint.name
        for constraint in DocumentChunk.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert "uq_document_chunks_document_id_chunk_index" in constraint_names

    embedding_col = DocumentChunk.__table__.c.embedding
    assert isinstance(embedding_col.type, Vector)
    assert embedding_col.type.dim == EMBEDDING_DIMENSIONS

    metadata_col = DocumentChunk.__table__.c.metadata
    assert isinstance(metadata_col.type, JSONB)


def test_uuid_primary_keys() -> None:
    models = (
        User,
        KnowledgeBase,
        Document,
        DocumentChunk,
        ChatSession,
        ChatMessage,
    )
    for model in models:
        pk = model.__table__.c.id
        assert isinstance(pk.type, UUID)
        assert pk.primary_key is True


def test_document_status_values() -> None:
    assert {status.value for status in DocumentStatus} == {
        "pending",
        "processing",
        "completed",
        "failed",
    }


def test_relationships_are_configured() -> None:
    assert User.knowledge_bases.property.mapper.class_ is KnowledgeBase
    assert KnowledgeBase.user.property.mapper.class_ is User
    assert KnowledgeBase.documents.property.mapper.class_ is Document
    assert Document.knowledge_base.property.mapper.class_ is KnowledgeBase
    assert Document.chunks.property.mapper.class_ is DocumentChunk
    assert DocumentChunk.document.property.mapper.class_ is Document
    assert User.chat_sessions.property.mapper.class_ is ChatSession
    assert ChatSession.user.property.mapper.class_ is User
    assert ChatSession.messages.property.mapper.class_ is ChatMessage
    assert ChatMessage.session.property.mapper.class_ is ChatSession
    assert KnowledgeBase.chat_sessions.property.mapper.class_ is ChatSession


def test_chunk_metadata_attr_maps_to_metadata_column() -> None:
    assert "chunk_metadata" in DocumentChunk.__mapper__.attrs
    assert DocumentChunk.__table__.c.metadata.name == "metadata"
