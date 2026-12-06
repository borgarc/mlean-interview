import pytest
from django.test import Client

from access.factories import make_user
from organization.models import Facility

ADD_URL = "/admin/organization/facility/add/"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("timezone", "accepted"), [("Europe/Madrid", True), ("Europe/Burgos", False)]
)
def test_admin_only_accepts_real_iana_timezones(timezone, accepted):
    client = Client()
    client.force_login(make_user(is_staff=True, is_superuser=True))

    client.post(ADD_URL, {"name": "Burgos", "timezone": timezone, "language": "es"})

    assert Facility.objects.filter(name="Burgos").exists() is accepted
