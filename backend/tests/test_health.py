"""Basic API smoke tests for versioned and ops endpoints."""

from fastapi.testclient import TestClient

from app.core.constants import API_V1_PREFIX


def test_index_points_to_versioned_api(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    payload = response.json()
    assert API_V1_PREFIX in payload["message"]
    assert "environment" in payload


def test_v1_root_returns_welcome_message(client: TestClient) -> None:
    response = client.get(f"{API_V1_PREFIX}/")

    assert response.status_code == 200
    payload = response.json()
    assert "Welcome to" in payload["message"]
    assert "environment" in payload


def test_v1_health_returns_healthy_status(client: TestClient) -> None:
    response = client.get(f"{API_V1_PREFIX}/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["app"]
    assert payload["environment"]


def test_unversioned_health_for_ops_probes(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
