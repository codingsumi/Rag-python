"""SSE streaming chat tests (mocked RAG / OpenAI)."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies.providers import get_embedding_provider, get_llm_client
from app.core.config import get_settings
from app.core.constants import API_V1_PREFIX
from app.main import create_app
from app.models.chat_session import ChatSession
from app.models.user import User
from app.rag.exceptions import LLMTimeoutError
from app.rag.models import Citation, RagAnswerResult, RagStreamEvent, TokenUsage
from app.schemas.chat import ChatMessageCreate
from app.services.chat_stream import format_sse, stream_message_events

KB = f"{API_V1_PREFIX}/knowledge-bases"
CHAT = f"{API_V1_PREFIX}/chat/sessions"
AUTH = f"{API_V1_PREFIX}/auth"


@dataclass
class _FakeProvider:
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] * 8 for _ in texts]

    async def aclose(self) -> None:
        return None


@dataclass
class _FakeLLM:
    model: str = "gpt-4o-mini"

    async def aclose(self) -> None:
        return None


@pytest.fixture
def client() -> Iterator[TestClient]:
    application = create_app()
    application.dependency_overrides[get_embedding_provider] = lambda: _FakeProvider()
    application.dependency_overrides[get_llm_client] = lambda: _FakeLLM()
    with TestClient(application) as test_client:
        yield test_client
    application.dependency_overrides.clear()


def _unique_email(prefix: str = "sse") -> str:
    return f"{prefix}.{uuid.uuid4().hex[:12]}@example.com"


def _auth_headers(client: TestClient, *, prefix: str = "user") -> dict[str, str]:
    email = _unique_email(prefix)
    password = "password12"
    client.post(f"{AUTH}/register", json={"email": email, "password": password})
    token = client.post(
        f"{AUTH}/login",
        json={"email": email, "password": password},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create_session(client: TestClient, headers: dict[str, str]) -> str:
    kb_id = client.post(KB, headers=headers, json={"name": "SSE KB"}).json()["id"]
    return client.post(
        CHAT,
        headers=headers,
        json={"knowledge_base_id": kb_id, "title": "Stream chat"},
    ).json()["id"]


def _parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    blocks = [block for block in body.split("\n\n") if block.strip()]
    for block in blocks:
        event_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.removeprefix("event:").strip()
            elif line.startswith("data:"):
                data_lines.append(line.removeprefix("data:").strip())
        if data_lines:
            events.append((event_name, json.loads("\n".join(data_lines))))
    return events


def _rag_result(*, chunk_id: uuid.UUID | None = None) -> RagAnswerResult:
    cid = chunk_id or uuid.uuid4()
    return RagAnswerResult(
        answer="The warranty lasts 24 months.",
        citations=(
            Citation(
                document_id=uuid.uuid4(),
                chunk_id=cid,
                chunk_index=0,
                source_filename="policy.txt",
                source_format="txt",
                page_number=2,
                page_numbers=(2,),
                section_indexes=(),
                start_char=0,
                end_char=20,
            ),
        ),
        retrieved_chunks_count=1,
        context_chunks_count=1,
        model="gpt-4o-mini",
        usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
        finish_reason="stop",
        no_context=False,
        prompt_version="v1",
    )


async def _fake_stream(
    *_args: object,
    **_kwargs: object,
) -> AsyncIterator[RagStreamEvent]:
    result = _rag_result()
    for piece in ("The warranty ", "lasts 24 months."):
        yield RagStreamEvent(type="token", text=piece)
    yield RagStreamEvent(type="result", result=result)


def test_format_sse_shape() -> None:
    frame = format_sse("token", {"text": "hi"})
    assert frame.startswith("event: token\n")
    assert 'data: {"text":"hi"}' in frame
    assert frame.endswith("\n\n")


def test_stream_requires_auth(client: TestClient) -> None:
    response = client.post(
        f"{CHAT}/{uuid.uuid4()}/messages/stream",
        json={"content": "Hello"},
    )
    assert response.status_code == 401


def test_stream_other_users_session_404(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="owna")
    headers_b = _auth_headers(client, prefix="ownb")
    session_id = _create_session(client, headers_a)
    response = client.post(
        f"{CHAT}/{session_id}/messages/stream",
        headers=headers_b,
        json={"content": "Hello"},
    )
    assert response.status_code == 404


def test_stream_success_event_order_and_persistence(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="ok")
    session_id = _create_session(client, headers)

    with (
        patch("app.services.chat_stream.stream_answer", new=_fake_stream),
        client.stream(
            "POST",
            f"{CHAT}/{session_id}/messages/stream",
            headers=headers,
            json={"content": "How long is the warranty?"},
        ) as response,
    ):
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        assert response.headers.get("cache-control") == "no-cache"
        assert response.headers.get("x-accel-buffering") == "no"
        body = "".join(response.iter_text())

    events = _parse_sse(body)
    names = [name for name, _ in events]
    assert names[0] == "start"
    assert "token" in names
    assert "citation" in names
    assert names[-1] == "complete"
    assert names.index("token") < names.index("citation") < names.index("complete")

    start = events[0][1]
    complete = events[-1][1]
    assert start["user_message_id"]
    assert complete["assistant_message_id"]
    assert "24 months" in complete["answer"]
    assert len(complete["citations"]) == 1
    assert complete["citations"][0]["page_number"] == 2

    token_text = "".join(data["text"] for name, data in events if name == "token")
    assert token_text == "The warranty lasts 24 months."

    detail = client.get(f"{CHAT}/{session_id}", headers=headers).json()
    assert detail["messages"]["total"] == 2
    roles = [item["role"] for item in detail["messages"]["items"]]
    assert roles == ["user", "assistant"]
    assert detail["messages"]["items"][0]["id"] == start["user_message_id"]
    assert detail["messages"]["items"][1]["id"] == complete["assistant_message_id"]
    assert len(detail["messages"]["items"][1]["citations"]) == 1


def test_stream_empty_retrieval_no_context(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="empty")
    session_id = _create_session(client, headers)

    async def _no_context_stream(
        *_args: object,
        **_kwargs: object,
    ) -> AsyncIterator[RagStreamEvent]:
        result = RagAnswerResult(
            answer=(
                "The knowledge base does not contain enough relevant "
                "information to answer this question."
            ),
            citations=(),
            retrieved_chunks_count=0,
            context_chunks_count=0,
            model="gpt-4o-mini",
            no_context=True,
        )
        yield RagStreamEvent(type="token", text=result.answer)
        yield RagStreamEvent(type="result", result=result)

    with (
        patch("app.services.chat_stream.stream_answer", new=_no_context_stream),
        client.stream(
            "POST",
            f"{CHAT}/{session_id}/messages/stream",
            headers=headers,
            json={"content": "Unknown topic?"},
        ) as response,
    ):
        body = "".join(response.iter_text())

    events = _parse_sse(body)
    names = [name for name, _ in events]
    assert names[0] == "start"
    assert "token" in names
    assert "citation" not in names
    assert names[-1] == "complete"
    assert events[-1][1]["metadata"]["no_context"] is True

    detail = client.get(f"{CHAT}/{session_id}", headers=headers).json()
    assert detail["messages"]["total"] == 2


def test_stream_llm_error_keeps_user_message_only(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="err")
    session_id = _create_session(client, headers)

    async def _failing_stream(
        *_args: object,
        **_kwargs: object,
    ) -> AsyncIterator[RagStreamEvent]:
        raise LLMTimeoutError("LLM provider request timed out")
        yield  # pragma: no cover

    with (
        patch("app.services.chat_stream.stream_answer", new=_failing_stream),
        client.stream(
            "POST",
            f"{CHAT}/{session_id}/messages/stream",
            headers=headers,
            json={"content": "Will this fail?"},
        ) as response,
    ):
        body = "".join(response.iter_text())

    events = _parse_sse(body)
    names = [name for name, _ in events]
    assert names[0] == "start"
    assert names[-1] == "error"
    assert events[-1][1]["message"] == "Failed to generate an answer"
    assert "complete" not in names

    detail = client.get(f"{CHAT}/{session_id}", headers=headers).json()
    assert detail["messages"]["total"] == 1
    assert detail["messages"]["items"][0]["role"] == "user"


@pytest.mark.asyncio
async def test_stream_disconnect_skips_assistant_persist() -> None:
    """Client disconnect after start must not persist an assistant message."""
    from sqlalchemy import func, select

    from app.db.session import create_db_engine, create_session_factory
    from app.models.chat_message import ChatMessage
    from app.models.enums import ChatMessageRole
    from app.models.knowledge_base import KnowledgeBase

    settings = get_settings()
    engine = create_db_engine(settings)
    factory = create_session_factory(engine)

    async def _always_disconnected() -> bool:
        return True

    try:
        async with factory() as session:
            owner = User(
                email=_unique_email("disc"),
                hashed_password="x" * 60,
                is_active=True,
            )
            session.add(owner)
            await session.flush()
            kb = KnowledgeBase(user_id=owner.id, name="Disc KB", description=None)
            session.add(kb)
            await session.flush()
            chat = ChatSession(
                user_id=owner.id,
                knowledge_base_id=kb.id,
                title="Disconnect",
            )
            session.add(chat)
            await session.commit()
            await session.refresh(owner)
            await session.refresh(chat)
            session_id = chat.id
            kb_id = kb.id

        with patch("app.services.chat_stream.stream_answer", new=_fake_stream):
            frames: list[str] = []
            async for frame in stream_message_events(
                session_factory=factory,
                owner=owner,
                chat_session_id=session_id,
                knowledge_base_id=kb_id,
                payload=ChatMessageCreate(content="Disconnect me"),
                embedding_provider=_FakeProvider(),
                llm_client=_FakeLLM(),
                settings=settings,
                is_disconnected=_always_disconnected,
            ):
                frames.append(frame)

        events = _parse_sse("".join(frames))
        names = [name for name, _ in events]
        assert names == ["start"]
        assert "complete" not in names

        async with factory() as session:
            total = await session.scalar(
                select(func.count())
                .select_from(ChatMessage)
                .where(ChatMessage.session_id == session_id)
            )
            roles = (
                (
                    await session.execute(
                        select(ChatMessage.role).where(
                            ChatMessage.session_id == session_id
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert int(total or 0) == 1
        assert roles == [ChatMessageRole.USER]
    finally:
        await engine.dispose()


def test_non_streaming_endpoint_still_works(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="nonstr")
    session_id = _create_session(client, headers)

    with patch(
        "app.services.chat.generate_answer",
        new_callable=AsyncMock,
        return_value=_rag_result(),
    ):
        response = client.post(
            f"{CHAT}/{session_id}/messages",
            headers=headers,
            json={"content": "How long is the warranty?"},
        )
    assert response.status_code == 201
    assert "24 months" in response.json()["assistant_message"]["content"]


def test_stream_no_duplicate_assistant_on_single_success(
    client: TestClient,
) -> None:
    headers = _auth_headers(client, prefix="nodup")
    session_id = _create_session(client, headers)

    with (
        patch("app.services.chat_stream.stream_answer", new=_fake_stream),
        client.stream(
            "POST",
            f"{CHAT}/{session_id}/messages/stream",
            headers=headers,
            json={"content": "Once only"},
        ) as response,
    ):
        body = "".join(response.iter_text())

    events = _parse_sse(body)
    completes = [data for name, data in events if name == "complete"]
    assert len(completes) == 1

    detail = client.get(f"{CHAT}/{session_id}", headers=headers).json()
    assistants = [
        item for item in detail["messages"]["items"] if item["role"] == "assistant"
    ]
    assert len(assistants) == 1
