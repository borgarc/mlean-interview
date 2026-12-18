"""Shared helpers for the Django admin tests."""

from django.test import Client

from access.factories import make_user


def superuser_client(facility):
    """A Django test client logged into the admin as a superuser of the Facility."""
    client = Client()
    client.force_login(make_user(facility=facility, is_staff=True, is_superuser=True))
    return client
