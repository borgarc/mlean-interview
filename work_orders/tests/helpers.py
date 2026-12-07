"""Shared helpers for the Work Order API tests."""

from rest_framework.test import APIClient

URL = "/api/work-orders/"


def detail_url(work_order):
    return f"{URL}{work_order.pk}/"


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client
