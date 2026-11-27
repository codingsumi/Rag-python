"""Chat session and message business logic (owner-scoped)."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.embeddings.base import EmbeddingProvider
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.models.enums import ChatMessageRole
from app.models.user import User
from app.rag.exceptions import InvalidQuestionError, RagError
from app.rag.llm import OpenAILLMClient
from app.rag.models import Citation, RagAnswerResult
from app.rag.service import generate_answer
from app.schemas.chat import ChatMessageCreate, ChatSessionCreate
from app.services import knowledge_base as kb_service

logger = logging.getLogger("app.chat")


class ChatError(Exception):
    """Base chat-service failure."""

    def __init__(self, message: str = "Chat operation failed") -> None:
        self.message = message
        super().__init__(message)


class ChatNotFoundError(ChatError):
    """Session missing or not owned by the caller."""


class KnowledgeBaseNotFoundError(ChatError):
    """Knowledge base missing or not owned by the caller."""


class ChatGenerationError(ChatError):
    """RAG generation failed after the user message was persisted."""


def citation_to_json(citation: Citation) -> dict[str, Any]:
    """Serialize a Citation dataclass for JSONB storage / API responses."""
    return {
        "document_id": str(citation.document_id),
        "chunk_id": str(citation.chunk_id),
        "chunk_index": citation.chunk_index,
        "source_filename": citation.source_filename,
        "source_format": citation.source_format,
        "page_number": citation.page_number,
        "page_numbers": list(citation.page_numbers),
        "section_indexes": list(citation.section_indexes),
        "start_char": citation.start_char,
        "end_char": citation.end_char,
    }


def build_assistant_metadata(result: RagAnswerResult) -> dict[str, Any]:
    """Store model/usage diagnostics without secrets or full source text."""
    usage: dict[str, Any] | None = None
    if result.usage is not None:
        usage = {
            "prompt_tokens": result.usage.prompt_tokens,
            "completion_tokens": result.usage.completion_tokens,
            "total_tokens": result.usage.total_tokens,
        }
    return {
        "model": result.model,
        "usage": usage,
        "finish_reason": result.finish_reason,
        "no_context": result.no_context,
        "prompt_version": result.prompt_version,
        "retrieved_chunks_count": result.retrieved_chunks_count,
        "context_chunks_count": result.context_chunks_count,
    }


async def create_session(
    session: AsyncSession,
    *,
    owner: User,
    payload: ChatSessionCreate,
) -> ChatSession:
    """Create a chat session for an owned Knowledge Base."""
    knowledge_base = await kb_service.get_owned_knowledge_base(
        session,
        owner_id=owner.id,
        knowledge_base_id=payload.knowledge_base_id,
    )
    if knowledge_base is None:
        raise KnowledgeBaseNotFoundError("Knowledge base not found")

    chat_session = ChatSession(
        user_id=owner.id,
        knowledge_base_id=knowledge_base.id,
        title=payload.title,
    )
    session.add(chat_session)
    await session.commit()
    await session.refresh(chat_session)
    return chat_session


async def list_sessions(
    session: AsyncSession,
    *,
    owner_id: uuid.UUID,
    skip: int = 0,
    limit: int = 20,
) -> tuple[list[ChatSession], int]:
    """List chat sessions for one owner, newest first."""
    total = await session.scalar(
        select(func.count())
        .select_from(ChatSession)
        .where(ChatSession.user_id == owner_id)
    )
    result = await session.execute(
        select(ChatSession)
        .where(ChatSession.user_id == owner_id)
        .order_by(ChatSession.updated_at.desc())
        .offset(skip)
        .limit(limit)
    )
    return list(result.scalars().all()), int(total or 0)


async def get_owned_session(
    session: AsyncSession,
    *,
    owner_id: uuid.UUID,
    session_id: uuid.UUID,
) -> ChatSession | None:
    """Return a session only if it belongs to owner_id; otherwise None."""
    result = await session.execute(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == owner_id,
        )
    )
    return result.scalar_one_or_none()


async def delete_session(
    session: AsyncSession,
    *,
    chat_session: ChatSession,
) -> None:
    """Delete a chat session (cascades messages via ORM/FK)."""
    await session.delete(chat_session)
    await session.commit()


async def list_session_messages(
    session: AsyncSession,
    *,
    session_id: uuid.UUID,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[ChatMessage], int]:
    """List messages for a session in chronological order."""
    total = await session.scalar(
        select(func.count())
        .select_from(ChatMessage)
        .where(ChatMessage.session_id == session_id)
    )
    result = await session.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
        .offset(skip)
        .limit(limit)
    )
    return list(result.scalars().all()), int(total or 0)


async def submit_message(
    session: AsyncSession,
    *,
    owner: User,
    chat_session: ChatSession,
    payload: ChatMessageCreate,
    embedding_provider: EmbeddingProvider,
    llm_client: OpenAILLMClient,
    settings: Settings | None = None,
) -> tuple[ChatMessage, ChatMessage]:
    """Persist the user turn, generate a grounded answer, persist assistant.

    Ownership of ``chat_session`` must already be verified by the caller.
    Re-checks Knowledge Base ownership before generation.

    If RAG generation fails after the user message is committed, the user
    message remains and ``ChatGenerationError`` is raised.
    """
    resolved = settings or get_settings()

    knowledge_base = await kb_service.get_owned_knowledge_base(
        session,
        owner_id=owner.id,
        knowledge_base_id=chat_session.knowledge_base_id,
    )
    if knowledge_base is None:
        raise KnowledgeBaseNotFoundError("Knowledge base not found")

    user_message = ChatMessage(
        session_id=chat_session.id,
        role=ChatMessageRole.USER,
        content=payload.content,
        citations=[],
        message_metadata={},
    )
    session.add(user_message)
    chat_session.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(user_message)

    try:
        rag_result = await generate_answer(
            session,
            question=payload.content,
            knowledge_base_id=chat_session.knowledge_base_id,
            embedding_provider=embedding_provider,
            llm_client=llm_client,
            settings=resolved,
        )
    except InvalidQuestionError as exc:
        raise ChatGenerationError(exc.message) from exc
    except RagError as exc:
        logger.warning(
            "chat_rag_failed session_id=%s error_type=%s",
            chat_session.id,
            type(exc).__name__,
        )
        raise ChatGenerationError("Failed to generate an answer") from exc
    except Exception as exc:
        logger.exception("chat_rag_unexpected session_id=%s", chat_session.id)
        raise ChatGenerationError("Failed to generate an answer") from exc

    assistant_message = ChatMessage(
        session_id=chat_session.id,
        role=ChatMessageRole.ASSISTANT,
        content=rag_result.answer,
        citations=[citation_to_json(item) for item in rag_result.citations],
        message_metadata=build_assistant_metadata(rag_result),
    )
    session.add(assistant_message)
    chat_session.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(assistant_message)
    await session.refresh(user_message)

    logger.info(
        "chat_message_exchange session_id=%s user_msg=%s assistant_msg=%s",
        chat_session.id,
        user_message.id,
        assistant_message.id,
    )
    return user_message, assistant_message
