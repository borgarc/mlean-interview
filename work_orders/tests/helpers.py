"""Shared helpers for the Work Order API tests."""

from rest_framework.test import APIClient

URL = "/api/work-orders/"


def list_url(view=None):
    return f"{URL}?view={view}" if view else URL


def detail_url(work_order, view=None):
    url = f"{URL}{work_order.pk}/"
    return f"{url}?view={view}" if view else url


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def results(response):
    """The Work Orders of a list page (the body is a cursor page)."""
    assert response.status_code == 200, response.json()
    return response.json()["results"]


def listed_ids(user, query=""):
    """Ids on the first list page the user gets, with an optional query string."""
    return {wo["id"] for wo in results(client_for(user).get(f"{URL}?{query}"))}


def transitions_url(work_order):
    return f"{URL}{work_order.pk}/transitions/"


def post_transition(user, work_order, to_status, **body):
    """The user asks to move the Work Order to `to_status`."""
    return client_for(user).post(
        transitions_url(work_order), {"to_status": to_status, **body}, format="json"
    )
