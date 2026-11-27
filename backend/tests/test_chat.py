"""HTTP tests for chat sessions and messages (RAG mocked)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies.providers import get_embedding_provider, get_llm_client
from app.core.constants import API_V1_PREFIX
from app.main import create_app
from app.rag.exceptions import LLMProviderError
from app.rag.models import Citation, RagAnswerResult, TokenUsage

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


def _unique_email(prefix: str = "chat") -> str:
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


def _create_kb(
    client: TestClient,
    headers: dict[str, str],
    name: str = "Chat KB",
) -> str:
    return client.post(KB, headers=headers, json={"name": name}).json()["id"]


def _rag_result(*, chunk_id: uuid.UUID | None = None) -> RagAnswerResult:
    cid = chunk_id or uuid.uuid4()
    did = uuid.uuid4()
    return RagAnswerResult(
        answer="The warranty lasts 24 months.",
        citations=(
            Citation(
                document_id=did,
                chunk_id=cid,
                chunk_index=0,
                source_filename="policy.txt",
                source_format="txt",
                page_number=2,
                page_numbers=(2,),
                section_indexes=(0,),
                start_char=0,
                end_char=40,
            ),
        ),
        retrieved_chunks_count=1,
        context_chunks_count=1,
        model="gpt-4o-mini",
        usage=TokenUsage(prompt_tokens=12, completion_tokens=8, total_tokens=20),
        finish_reason="stop",
        no_context=False,
        prompt_version="v1",
    )


def test_create_session_requires_auth(client: TestClient) -> None:
    response = client.post(
        CHAT,
        json={"knowledge_base_id": str(uuid.uuid4())},
    )
    assert response.status_code == 401


def test_create_session_success(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="create")
    kb_id = _create_kb(client, headers)
    response = client.post(
        CHAT,
        headers=headers,
        json={"knowledge_base_id": kb_id, "title": "  Warranty Qs  "},
    )
    assert response.status_code == 201
    payload = response.json()
    assert payload["title"] == "Warranty Qs"
    assert payload["knowledge_base_id"] == kb_id
    assert "id" in payload
    assert "user_id" in payload


def test_create_session_default_title(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="deftitle")
    kb_id = _create_kb(client, headers)
    response = client.post(CHAT, headers=headers, json={"knowledge_base_id": kb_id})
    assert response.status_code == 201
    assert response.json()["title"] == "New chat"


def test_create_session_other_users_kb_returns_404(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="kba")
    headers_b = _auth_headers(client, prefix="kbb")
    kb_id = _create_kb(client, headers_a, name="Private KB")
    response = client.post(
        CHAT,
        headers=headers_b,
        json={"knowledge_base_id": kb_id},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Knowledge base not found"


def test_create_session_missing_kb_returns_404(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="misskb")
    response = client.post(
        CHAT,
        headers=headers,
        json={"knowledge_base_id": str(uuid.uuid4())},
    )
    assert response.status_code == 404


def test_list_sessions_only_current_user(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="lista")
    headers_b = _auth_headers(client, prefix="listb")
    kb_a = _create_kb(client, headers_a, name="A")
    kb_b = _create_kb(client, headers_b, name="B")
    client.post(
        CHAT,
        headers=headers_a,
        json={"knowledge_base_id": kb_a, "title": "A1"},
    )
    client.post(
        CHAT,
        headers=headers_a,
        json={"knowledge_base_id": kb_a, "title": "A2"},
    )
    client.post(
        CHAT,
        headers=headers_b,
        json={"knowledge_base_id": kb_b, "title": "B1"},
    )

    response = client.get(CHAT, headers=headers_a)
    assert response.status_code == 200
    payload = response.json()
    titles = {item["title"] for item in payload["items"]}
    assert titles == {"A1", "A2"}
    assert payload["total"] == 2


def test_list_sessions_pagination(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="page")
    kb_id = _create_kb(client, headers)
    for index in range(5):
        client.post(
            CHAT,
            headers=headers,
            json={"knowledge_base_id": kb_id, "title": f"S-{index}"},
        )
    page = client.get(f"{CHAT}?skip=1&limit=2", headers=headers)
    assert page.status_code == 200
    payload = page.json()
    assert payload["skip"] == 1
    assert payload["limit"] == 2
    assert payload["total"] == 5
    assert len(payload["items"]) == 2


def test_get_session_with_empty_messages(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="getempty")
    kb_id = _create_kb(client, headers)
    session_id = client.post(
        CHAT, headers=headers, json={"knowledge_base_id": kb_id}
    ).json()["id"]
    response = client.get(f"{CHAT}/{session_id}", headers=headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["session"]["id"] == session_id
    assert payload["messages"]["total"] == 0
    assert payload["messages"]["items"] == []


def test_get_other_users_session_returns_404(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="owna")
    headers_b = _auth_headers(client, prefix="ownb")
    kb_id = _create_kb(client, headers_a)
    session_id = client.post(
        CHAT, headers=headers_a, json={"knowledge_base_id": kb_id}
    ).json()["id"]
    response = client.get(f"{CHAT}/{session_id}", headers=headers_b)
    assert response.status_code == 404
    assert response.json()["detail"] == "Chat session not found"


def test_delete_session_and_messages(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="del")
    kb_id = _create_kb(client, headers)
    session_id = client.post(
        CHAT, headers=headers, json={"knowledge_base_id": kb_id}
    ).json()["id"]

    with patch(
        "app.services.chat.generate_answer",
        new_callable=AsyncMock,
        return_value=_rag_result(),
    ):
        client.post(
            f"{CHAT}/{session_id}/messages",
            headers=headers,
            json={"content": "How long is the warranty?"},
        )

    deleted = client.delete(f"{CHAT}/{session_id}", headers=headers)
    assert deleted.status_code == 204
    assert client.get(f"{CHAT}/{session_id}", headers=headers).status_code == 404


def test_delete_other_users_session_returns_404(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="dela")
    headers_b = _auth_headers(client, prefix="delb")
    kb_id = _create_kb(client, headers_a)
    session_id = client.post(
        CHAT, headers=headers_a, json={"knowledge_base_id": kb_id}
    ).json()["id"]
    response = client.delete(f"{CHAT}/{session_id}", headers=headers_b)
    assert response.status_code == 404


def test_post_message_requires_auth(client: TestClient) -> None:
    response = client.post(
        f"{CHAT}/{uuid.uuid4()}/messages",
        json={"content": "Hello"},
    )
    assert response.status_code == 401


def test_post_message_success_persists_citations(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="msgok")
    kb_id = _create_kb(client, headers)
    session_id = client.post(
        CHAT, headers=headers, json={"knowledge_base_id": kb_id}
    ).json()["id"]
    chunk_id = uuid.uuid4()
    rag = _rag_result(chunk_id=chunk_id)

    with patch(
        "app.services.chat.generate_answer",
        new_callable=AsyncMock,
        return_value=rag,
    ) as mocked:
        response = client.post(
            f"{CHAT}/{session_id}/messages",
            headers=headers,
            json={"content": "How long is the warranty?"},
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["user_message"]["role"] == "user"
    assert payload["user_message"]["content"] == "How long is the warranty?"
    assert payload["user_message"]["citations"] == []
    assistant = payload["assistant_message"]
    assert assistant["role"] == "assistant"
    assert "24 months" in assistant["content"]
    assert len(assistant["citations"]) == 1
    assert assistant["citations"][0]["chunk_id"] == str(chunk_id)
    assert assistant["citations"][0]["page_number"] == 2
    assert assistant["citations"][0]["source_filename"] == "policy.txt"
    assert assistant["metadata"]["model"] == "gpt-4o-mini"
    assert assistant["metadata"]["usage"]["total_tokens"] == 20
    mocked.assert_awaited_once()
    assert mocked.await_args.kwargs["knowledge_base_id"] == uuid.UUID(kb_id)

    detail = client.get(f"{CHAT}/{session_id}", headers=headers).json()
    assert detail["messages"]["total"] == 2
    roles = [item["role"] for item in detail["messages"]["items"]]
    assert roles == ["user", "assistant"]


def test_message_pagination_and_ordering(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="msgpage")
    kb_id = _create_kb(client, headers)
    session_id = client.post(
        CHAT, headers=headers, json={"knowledge_base_id": kb_id}
    ).json()["id"]

    with patch(
        "app.services.chat.generate_answer",
        new_callable=AsyncMock,
        side_effect=[
            RagAnswerResult(
                answer=f"Answer {index}",
                citations=(),
                retrieved_chunks_count=0,
                context_chunks_count=0,
                model="gpt-4o-mini",
                no_context=True,
            )
            for index in range(3)
        ],
    ):
        for index in range(3):
            client.post(
                f"{CHAT}/{session_id}/messages",
                headers=headers,
                json={"content": f"Question {index}"},
            )

    page = client.get(f"{CHAT}/{session_id}?skip=0&limit=2", headers=headers)
    assert page.status_code == 200
    payload = page.json()
    assert payload["messages"]["total"] == 6
    assert len(payload["messages"]["items"]) == 2
    assert payload["messages"]["items"][0]["content"] == "Question 0"
    assert payload["messages"]["items"][1]["content"] == "Answer 0"


def test_post_message_rejects_blank_content(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="blank")
    kb_id = _create_kb(client, headers)
    session_id = client.post(
        CHAT, headers=headers, json={"knowledge_base_id": kb_id}
    ).json()["id"]
    assert (
        client.post(
            f"{CHAT}/{session_id}/messages",
            headers=headers,
            json={"content": "   "},
        ).status_code
        == 422
    )


def test_post_message_other_users_session_404(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="msga")
    headers_b = _auth_headers(client, prefix="msgb")
    kb_id = _create_kb(client, headers_a)
    session_id = client.post(
        CHAT, headers=headers_a, json={"knowledge_base_id": kb_id}
    ).json()["id"]
    response = client.post(
        f"{CHAT}/{session_id}/messages",
        headers=headers_b,
        json={"content": "Hijack?"},
    )
    assert response.status_code == 404


def test_rag_failure_keeps_user_message_returns_502(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="fail")
    kb_id = _create_kb(client, headers)
    session_id = client.post(
        CHAT, headers=headers, json={"knowledge_base_id": kb_id}
    ).json()["id"]

    with patch(
        "app.services.chat.generate_answer",
        new_callable=AsyncMock,
        side_effect=LLMProviderError("provider down"),
    ):
        response = client.post(
            f"{CHAT}/{session_id}/messages",
            headers=headers,
            json={"content": "Will this fail?"},
        )

    assert response.status_code == 502
    assert response.json()["detail"] == "Failed to generate an answer"

    detail = client.get(f"{CHAT}/{session_id}", headers=headers).json()
    assert detail["messages"]["total"] == 1
    assert detail["messages"]["items"][0]["role"] == "user"
    assert detail["messages"]["items"][0]["content"] == "Will this fail?"


def test_missing_session_message_returns_404(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="nosess")
    response = client.post(
        f"{CHAT}/{uuid.uuid4()}/messages",
        headers=headers,
        json={"content": "Hello"},
    )
    assert response.status_code == 404
