"""HTTP tests for knowledge-base CRUD (owner-scoped)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.constants import API_V1_PREFIX
from app.main import create_app

KB = f"{API_V1_PREFIX}/knowledge-bases"
AUTH = f"{API_V1_PREFIX}/auth"


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


def _unique_email(prefix: str = "kb") -> str:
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


def test_create_knowledge_base_success(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="create")
    response = client.post(
        KB,
        headers=headers,
        json={"name": "  My KB  ", "description": "  notes  "},
    )
    assert response.status_code == 201
    payload = response.json()
    assert payload["name"] == "My KB"
    assert payload["description"] == "notes"
    assert "id" in payload
    assert "user_id" in payload
    assert "created_at" in payload
    assert "updated_at" in payload


def test_create_requires_authentication(client: TestClient) -> None:
    response = client.post(KB, json={"name": "No Auth"})
    assert response.status_code == 401


def test_create_rejects_empty_or_whitespace_name(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="empty")
    assert client.post(KB, headers=headers, json={"name": ""}).status_code == 422
    assert client.post(KB, headers=headers, json={"name": "   "}).status_code == 422


def test_create_allows_optional_description(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="nodesc")
    response = client.post(KB, headers=headers, json={"name": "Only Name"})
    assert response.status_code == 201
    assert response.json()["description"] is None


def test_list_only_current_user_records(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="lista")
    headers_b = _auth_headers(client, prefix="listb")
    client.post(KB, headers=headers_a, json={"name": "A1"})
    client.post(KB, headers=headers_a, json={"name": "A2"})
    client.post(KB, headers=headers_b, json={"name": "B1"})

    response = client.get(KB, headers=headers_a)
    assert response.status_code == 200
    payload = response.json()
    names = {item["name"] for item in payload["items"]}
    assert names == {"A1", "A2"}
    assert payload["total"] == 2
    assert all(item["name"] != "B1" for item in payload["items"])


def test_list_pagination(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="page")
    for index in range(5):
        client.post(KB, headers=headers, json={"name": f"KB-{index}"})

    page = client.get(f"{KB}?skip=1&limit=2", headers=headers)
    assert page.status_code == 200
    payload = page.json()
    assert payload["skip"] == 1
    assert payload["limit"] == 2
    assert payload["total"] == 5
    assert len(payload["items"]) == 2


def test_get_owned_knowledge_base(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="get")
    created = client.post(KB, headers=headers, json={"name": "Readable"}).json()
    response = client.get(f"{KB}/{created['id']}", headers=headers)
    assert response.status_code == 200
    assert response.json()["name"] == "Readable"


def test_get_nonexistent_returns_404(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="miss")
    response = client.get(f"{KB}/{uuid.uuid4()}", headers=headers)
    assert response.status_code == 404
    assert response.json()["detail"] == "Knowledge base not found"


def test_get_other_users_kb_returns_404(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="ownera")
    headers_b = _auth_headers(client, prefix="ownerb")
    kb_id = client.post(KB, headers=headers_a, json={"name": "Secret"}).json()["id"]

    response = client.get(f"{KB}/{kb_id}", headers=headers_b)
    assert response.status_code == 404
    assert response.json()["detail"] == "Knowledge base not found"


def test_update_name_and_description(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="upd")
    kb_id = client.post(
        KB, headers=headers, json={"name": "Old", "description": "d1"}
    ).json()["id"]

    response = client.patch(
        f"{KB}/{kb_id}",
        headers=headers,
        json={"name": "  New Name  ", "description": "d2"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "New Name"
    assert payload["description"] == "d2"


def test_partial_update_description_only(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="partial")
    kb_id = client.post(
        KB, headers=headers, json={"name": "Keep", "description": "old"}
    ).json()["id"]

    response = client.patch(
        f"{KB}/{kb_id}",
        headers=headers,
        json={"description": "new-only"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "Keep"
    assert payload["description"] == "new-only"


def test_update_rejects_empty_name(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="badupd")
    kb_id = client.post(KB, headers=headers, json={"name": "Ok"}).json()["id"]
    response = client.patch(
        f"{KB}/{kb_id}",
        headers=headers,
        json={"name": "   "},
    )
    assert response.status_code == 422


def test_update_other_users_kb_returns_404(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="upda")
    headers_b = _auth_headers(client, prefix="updb")
    kb_id = client.post(KB, headers=headers_a, json={"name": "A"}).json()["id"]
    response = client.patch(
        f"{KB}/{kb_id}",
        headers=headers_b,
        json={"name": "Hijack"},
    )
    assert response.status_code == 404


def test_delete_owned_knowledge_base(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="del")
    kb_id = client.post(KB, headers=headers, json={"name": "Gone"}).json()["id"]
    response = client.delete(f"{KB}/{kb_id}", headers=headers)
    assert response.status_code == 204
    assert client.get(f"{KB}/{kb_id}", headers=headers).status_code == 404


def test_delete_nonexistent_returns_404(client: TestClient) -> None:
    headers = _auth_headers(client, prefix="delmiss")
    response = client.delete(f"{KB}/{uuid.uuid4()}", headers=headers)
    assert response.status_code == 404


def test_delete_other_users_kb_returns_404(client: TestClient) -> None:
    headers_a = _auth_headers(client, prefix="dela")
    headers_b = _auth_headers(client, prefix="delb")
    kb_id = client.post(KB, headers=headers_a, json={"name": "Protected"}).json()["id"]
    response = client.delete(f"{KB}/{kb_id}", headers=headers_b)
    assert response.status_code == 404
    # Still exists for owner A.
    assert client.get(f"{KB}/{kb_id}", headers=headers_a).status_code == 200


def test_health_still_works(client: TestClient) -> None:
    assert client.get(f"{API_V1_PREFIX}/health").status_code == 200
    assert client.get(f"{API_V1_PREFIX}/health/db").status_code == 200
