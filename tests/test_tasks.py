import pytest
from django.urls import reverse

from apps.core.tasks import ping

pytestmark = pytest.mark.django_db


def test_ping_task_returns_pong():
    assert ping() == "pong"


def test_enqueue_requires_authentication(api_client):
    response = api_client.post(reverse("task-ping"))

    assert response.status_code == 401


def test_enqueue_ping_and_read_its_result(auth_client):
    response = auth_client.post(reverse("task-ping"))

    assert response.status_code == 202
    task_id = response.json()["task_id"]

    response = auth_client.get(reverse("task-status", args=[task_id]))

    assert response.status_code == 200
    assert response.json() == {"task_id": task_id, "status": "SUCCESS", "result": "pong"}


def test_unknown_task_is_pending(auth_client):
    response = auth_client.get(reverse("task-status", args=["does-not-exist"]))

    assert response.status_code == 200
    assert response.json()["status"] == "PENDING"
    assert response.json()["result"] is None
