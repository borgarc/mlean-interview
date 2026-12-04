import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db

URL = reverse("health")


def test_health_ok_when_dependencies_are_up(api_client):
    response = api_client.get(URL)

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "redis": "ok"},
    }


def test_health_is_public(api_client):
    response = api_client.get(URL)

    assert response.status_code != 401


def test_health_returns_503_when_redis_is_down(api_client, settings):
    settings.REDIS_URL = "redis://127.0.0.1:1/0"

    response = api_client.get(URL)

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "redis": "error"}


def test_health_returns_503_when_database_is_down(api_client, monkeypatch):
    from django.db import DatabaseError

    def broken_cursor(*args, **kwargs):
        raise DatabaseError("boom")

    monkeypatch.setattr("apps.core.health.connection.cursor", broken_cursor)

    response = api_client.get(URL)

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "error", "redis": "ok"}
