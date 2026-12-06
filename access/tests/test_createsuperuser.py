import pytest
from django.core.management import call_command

from access.models import User
from organization.factories import make_facility


@pytest.mark.django_db
def test_createsuperuser_accepts_the_facility_id(monkeypatch):
    # createsuperuser passes ForeignKey REQUIRED_FIELDS as the raw id, not an instance.
    facility = make_facility(name="Burgos")
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "una-clave-larga-123")

    call_command(
        "createsuperuser",
        interactive=False,
        username="mlean-admin",
        email="",
        facility=str(facility.pk),
        verbosity=0,
    )

    admin = User.objects.get(username="mlean-admin")
    assert admin.is_superuser
    assert admin.facility == facility
