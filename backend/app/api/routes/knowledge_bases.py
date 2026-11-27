"""Knowledge-base CRUD routes (authenticated, owner-scoped)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.knowledge_base import (
    KnowledgeBaseCreate,
    KnowledgeBaseListResponse,
    KnowledgeBaseResponse,
    KnowledgeBaseUpdate,
)
from app.services import knowledge_base as kb_service

router = APIRouter(prefix="/knowledge-bases", tags=["knowledge-bases"])


def _not_found() -> HTTPException:
    """Uniform 404 — does not reveal whether another user's KB exists."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Knowledge base not found",
    )


@router.post(
    "",
    response_model=KnowledgeBaseResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_knowledge_base(
    payload: KnowledgeBaseCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KnowledgeBaseResponse:
    """Create a knowledge base owned by the current user."""
    knowledge_base = await kb_service.create_knowledge_base(
        db,
        owner=current_user,
        payload=payload,
    )
    return KnowledgeBaseResponse.model_validate(knowledge_base)


@router.get("", response_model=KnowledgeBaseListResponse)
async def list_knowledge_bases(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KnowledgeBaseListResponse:
    """List the current user's knowledge bases (newest first)."""
    items, total = await kb_service.list_knowledge_bases(
        db,
        owner_id=current_user.id,
        skip=skip,
        limit=limit,
    )
    return KnowledgeBaseListResponse(
        items=[KnowledgeBaseResponse.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{knowledge_base_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(
    knowledge_base_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KnowledgeBaseResponse:
    """Fetch one owned knowledge base."""
    knowledge_base = await kb_service.get_owned_knowledge_base(
        db,
        owner_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
    )
    if knowledge_base is None:
        raise _not_found()
    return KnowledgeBaseResponse.model_validate(knowledge_base)


@router.patch("/{knowledge_base_id}", response_model=KnowledgeBaseResponse)
async def update_knowledge_base(
    knowledge_base_id: uuid.UUID,
    payload: KnowledgeBaseUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KnowledgeBaseResponse:
    """Partially update an owned knowledge base."""
    knowledge_base = await kb_service.get_owned_knowledge_base(
        db,
        owner_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
    )
    if knowledge_base is None:
        raise _not_found()
    updated = await kb_service.update_knowledge_base(
        db,
        knowledge_base=knowledge_base,
        payload=payload,
    )
    return KnowledgeBaseResponse.model_validate(updated)


@router.delete(
    "/{knowledge_base_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_knowledge_base(
    knowledge_base_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete an owned knowledge base (cascades documents/chunks)."""
    knowledge_base = await kb_service.get_owned_knowledge_base(
        db,
        owner_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
    )
    if knowledge_base is None:
        raise _not_found()
    await kb_service.delete_knowledge_base(db, knowledge_base=knowledge_base)
