"""SSE event helpers and streaming chat message orchestration."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.embeddings.base import EmbeddingProvider
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.models.enums import ChatMessageRole
from app.models.user import User
from app.rag.exceptions import RagError
from app.rag.llm import OpenAILLMClient
from app.rag.models import RagAnswerResult
from app.rag.service import stream_answer
from app.schemas.chat import ChatMessageCreate
from app.services import knowledge_base as kb_service
from app.services.chat import (
    KnowledgeBaseNotFoundError,
    build_assistant_metadata,
    citation_to_json,
)

logger = logging.getLogger("app.chat")

DisconnectCheck = Callable[[], Awaitable[bool]]


def format_sse(event: str, data: dict[str, Any]) -> str:
    """Encode one Server-Sent Event (JSON data payload)."""
    payload = json.dumps(data, default=str, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n"


async def stream_message_events(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    owner: User,
    chat_session_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    payload: ChatMessageCreate,
    embedding_provider: EmbeddingProvider,
    llm_client: OpenAILLMClient,
    settings: Settings,
    is_disconnected: DisconnectCheck | None = None,
) -> AsyncIterator[str]:
    """Yield SSE frames for a chat turn.

    Persists the user message once up front. Persists the assistant message
    only after a successful stream + citation resolution. Incomplete streams
    never create an assistant row.
    """
    user_message_id: uuid.UUID | None = None
    assistant_persisted = False

    try:
        async with session_factory() as session:
            knowledge_base = await kb_service.get_owned_knowledge_base(
                session,
                owner_id=owner.id,
                knowledge_base_id=knowledge_base_id,
            )
            if knowledge_base is None:
                raise KnowledgeBaseNotFoundError("Knowledge base not found")

            chat_session = await session.get(ChatSession, chat_session_id)
            if chat_session is None or chat_session.user_id != owner.id:
                # Should be rare after route pre-check; treat as not found.
                yield format_sse("error", {"message": "Chat session not found"})
                return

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
            user_message_id = user_message.id

        yield format_sse(
            "start",
            {
                "session_id": str(chat_session_id),
                "user_message_id": str(user_message_id),
                "model": llm_client.model,
            },
        )

        if is_disconnected is not None and await is_disconnected():
            logger.info(
                "chat_stream_disconnected_early session_id=%s user_msg=%s",
                chat_session_id,
                user_message_id,
            )
            return

        rag_result: RagAnswerResult | None = None

        async with session_factory() as session:
            async for event in stream_answer(
                session,
                question=payload.content,
                knowledge_base_id=knowledge_base_id,
                embedding_provider=embedding_provider,
                llm_client=llm_client,
                settings=settings,
            ):
                if is_disconnected is not None and await is_disconnected():
                    logger.info(
                        "chat_stream_cancelled session_id=%s user_msg=%s",
                        chat_session_id,
                        user_message_id,
                    )
                    return

                if event.type == "token" and event.text is not None:
                    yield format_sse("token", {"text": event.text})
                elif event.type == "result" and event.result is not None:
                    rag_result = event.result

        if rag_result is None:
            yield format_sse("error", {"message": "Failed to generate an answer"})
            return

        if is_disconnected is not None and await is_disconnected():
            logger.info(
                "chat_stream_disconnected_before_persist session_id=%s",
                chat_session_id,
            )
            return

        citations_json = [citation_to_json(item) for item in rag_result.citations]
        for citation in citations_json:
            yield format_sse("citation", citation)

        async with session_factory() as session:
            chat_session = await session.get(ChatSession, chat_session_id)
            if chat_session is None:
                yield format_sse("error", {"message": "Chat session not found"})
                return
            assistant_message = ChatMessage(
                session_id=chat_session.id,
                role=ChatMessageRole.ASSISTANT,
                content=rag_result.answer,
                citations=citations_json,
                message_metadata=build_assistant_metadata(rag_result),
            )
            session.add(assistant_message)
            chat_session.updated_at = datetime.now(UTC)
            await session.commit()
            await session.refresh(assistant_message)
            assistant_persisted = True
            assistant_id = assistant_message.id

        yield format_sse(
            "complete",
            {
                "session_id": str(chat_session_id),
                "user_message_id": str(user_message_id),
                "assistant_message_id": str(assistant_id),
                "answer": rag_result.answer,
                "citations": citations_json,
                "metadata": build_assistant_metadata(rag_result),
            },
        )
        logger.info(
            "chat_stream_complete session_id=%s user_msg=%s assistant_msg=%s",
            chat_session_id,
            user_message_id,
            assistant_id,
        )
    except KnowledgeBaseNotFoundError:
        yield format_sse("error", {"message": "Knowledge base not found"})
    except RagError as exc:
        logger.warning(
            "chat_stream_rag_failed session_id=%s error_type=%s",
            chat_session_id,
            type(exc).__name__,
        )
        yield format_sse("error", {"message": "Failed to generate an answer"})
    except Exception:
        logger.exception("chat_stream_unexpected session_id=%s", chat_session_id)
        yield format_sse("error", {"message": "Failed to generate an answer"})
    finally:
        if user_message_id and not assistant_persisted:
            logger.info(
                "chat_stream_no_assistant session_id=%s user_msg=%s",
                chat_session_id,
                user_message_id,
            )
