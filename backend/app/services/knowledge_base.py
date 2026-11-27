"""Knowledge-base business logic (owner-scoped)."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.schemas.knowledge_base import KnowledgeBaseCreate, KnowledgeBaseUpdate


async def create_knowledge_base(
    session: AsyncSession,
    *,
    owner: User,
    payload: KnowledgeBaseCreate,
) -> KnowledgeBase:
    """Create a knowledge base owned by the authenticated user."""
    knowledge_base = KnowledgeBase(
        user_id=owner.id,
        name=payload.name,
        description=payload.description,
    )
    session.add(knowledge_base)
    await session.commit()
    await session.refresh(knowledge_base)
    return knowledge_base


async def list_knowledge_bases(
    session: AsyncSession,
    *,
    owner_id: uuid.UUID,
    skip: int = 0,
    limit: int = 20,
) -> tuple[list[KnowledgeBase], int]:
    """List knowledge bases for one owner, newest first."""
    total = await session.scalar(
        select(func.count())
        .select_from(KnowledgeBase)
        .where(KnowledgeBase.user_id == owner_id)
    )
    result = await session.execute(
        select(KnowledgeBase)
        .where(KnowledgeBase.user_id == owner_id)
        .order_by(KnowledgeBase.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    return list(result.scalars().all()), int(total or 0)


async def get_owned_knowledge_base(
    session: AsyncSession,
    *,
    owner_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
) -> KnowledgeBase | None:
    """Return a KB only if it belongs to owner_id; otherwise None (→ 404)."""
    result = await session.execute(
        select(KnowledgeBase).where(
            KnowledgeBase.id == knowledge_base_id,
            KnowledgeBase.user_id == owner_id,
        )
    )
    return result.scalar_one_or_none()


async def update_knowledge_base(
    session: AsyncSession,
    *,
    knowledge_base: KnowledgeBase,
    payload: KnowledgeBaseUpdate,
) -> KnowledgeBase:
    """Apply a partial update to an already-authorized knowledge base."""
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(knowledge_base, field, value)
    await session.commit()
    await session.refresh(knowledge_base)
    return knowledge_base


async def delete_knowledge_base(
    session: AsyncSession,
    *,
    knowledge_base: KnowledgeBase,
) -> None:
    """Delete a knowledge base (cascades to documents/chunks via ORM FKs)."""
    await session.delete(knowledge_base)
    await session.commit()
