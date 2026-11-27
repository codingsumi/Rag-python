"""Authenticated chat session and message routes."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.dependencies.auth import get_current_user
from app.api.dependencies.providers import get_embedding_provider, get_llm_client
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.embeddings.base import EmbeddingProvider
from app.models.user import User
from app.rag.llm import OpenAILLMClient
from app.schemas.chat import (
    ChatMessageCreate,
    ChatMessageExchangeResponse,
    ChatMessageListResponse,
    ChatMessageResponse,
    ChatSessionCreate,
    ChatSessionDetailResponse,
    ChatSessionListResponse,
    ChatSessionResponse,
)
from app.services import chat as chat_service
from app.services.chat_stream import stream_message_events

router = APIRouter(prefix="/chat/sessions", tags=["chat"])

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _session_not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Chat session not found",
    )


def _kb_not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Knowledge base not found",
    )


@router.post(
    "",
    response_model=ChatSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_chat_session(
    payload: ChatSessionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatSessionResponse:
    """Create a chat session for an owned Knowledge Base."""
    try:
        chat_session = await chat_service.create_session(
            db,
            owner=current_user,
            payload=payload,
        )
    except chat_service.KnowledgeBaseNotFoundError:
        raise _kb_not_found() from None
    return ChatSessionResponse.model_validate(chat_session)


@router.get("", response_model=ChatSessionListResponse)
async def list_chat_sessions(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatSessionListResponse:
    """List the current user's chat sessions (newest activity first)."""
    items, total = await chat_service.list_sessions(
        db,
        owner_id=current_user.id,
        skip=skip,
        limit=limit,
    )
    return ChatSessionListResponse(
        items=[ChatSessionResponse.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{session_id}", response_model=ChatSessionDetailResponse)
async def get_chat_session(
    session_id: uuid.UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatSessionDetailResponse:
    """Fetch an owned session with a paginated page of messages."""
    chat_session = await chat_service.get_owned_session(
        db,
        owner_id=current_user.id,
        session_id=session_id,
    )
    if chat_session is None:
        raise _session_not_found()

    messages, total = await chat_service.list_session_messages(
        db,
        session_id=chat_session.id,
        skip=skip,
        limit=limit,
    )
    return ChatSessionDetailResponse(
        session=ChatSessionResponse.model_validate(chat_session),
        messages=ChatMessageListResponse(
            items=[ChatMessageResponse.from_orm_message(item) for item in messages],
            total=total,
            skip=skip,
            limit=limit,
        ),
    )


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_chat_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete an owned chat session and its messages."""
    chat_session = await chat_service.get_owned_session(
        db,
        owner_id=current_user.id,
        session_id=session_id,
    )
    if chat_session is None:
        raise _session_not_found()
    await chat_service.delete_session(db, chat_session=chat_session)


@router.post(
    "/{session_id}/messages",
    response_model=ChatMessageExchangeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_chat_message(
    session_id: uuid.UUID,
    payload: ChatMessageCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    embedding_provider: EmbeddingProvider = Depends(get_embedding_provider),
    llm_client: OpenAILLMClient = Depends(get_llm_client),
    settings: Settings = Depends(get_settings),
) -> ChatMessageExchangeResponse:
    """Submit a user message and return the grounded assistant reply."""
    chat_session = await chat_service.get_owned_session(
        db,
        owner_id=current_user.id,
        session_id=session_id,
    )
    if chat_session is None:
        raise _session_not_found()

    try:
        user_message, assistant_message = await chat_service.submit_message(
            db,
            owner=current_user,
            chat_session=chat_session,
            payload=payload,
            embedding_provider=embedding_provider,
            llm_client=llm_client,
            settings=settings,
        )
    except chat_service.KnowledgeBaseNotFoundError:
        raise _kb_not_found() from None
    except chat_service.ChatGenerationError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to generate an answer",
        ) from None

    return ChatMessageExchangeResponse(
        user_message=ChatMessageResponse.from_orm_message(user_message),
        assistant_message=ChatMessageResponse.from_orm_message(assistant_message),
    )


@router.post("/{session_id}/messages/stream")
async def stream_chat_message(
    session_id: uuid.UUID,
    payload: ChatMessageCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    embedding_provider: EmbeddingProvider = Depends(get_embedding_provider),
    llm_client: OpenAILLMClient = Depends(get_llm_client),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Stream a grounded assistant reply via Server-Sent Events."""
    chat_session = await chat_service.get_owned_session(
        db,
        owner_id=current_user.id,
        session_id=session_id,
    )
    if chat_session is None:
        raise _session_not_found()

    # Capture IDs before the request DB session closes with the response.
    owned_session_id = chat_session.id
    knowledge_base_id = chat_session.knowledge_base_id
    session_factory: async_sessionmaker[AsyncSession] = (
        request.app.state.session_factory
    )

    async def event_generator() -> AsyncIterator[str]:
        async for frame in stream_message_events(
            session_factory=session_factory,
            owner=current_user,
            chat_session_id=owned_session_id,
            knowledge_base_id=knowledge_base_id,
            payload=payload,
            embedding_provider=embedding_provider,
            llm_client=llm_client,
            settings=settings,
            is_disconnected=request.is_disconnected,
        ):
            yield frame

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )
