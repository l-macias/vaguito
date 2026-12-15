from importlib.metadata import version

from fastapi.testclient import TestClient
from vaguito.core.config import get_settings
from vaguito.main import create_app


def test_health_endpoint() -> None:
    settings = get_settings()

    with TestClient(create_app()) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200

    assert response.json() == {
        "status": "ok",
        "service": settings.app_name,
        "version": version("vaguito-server"),
        "environment": settings.environment,
    }


def test_openapi_is_available() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/openapi.json")

    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]


def test_readiness_endpoint() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 200

    assert response.json() == {
        "status": "ready",
        "database": "connected",
    }
