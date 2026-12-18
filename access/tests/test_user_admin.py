import pytest

from access.factories import make_user
from access.models import User
from access.tests.helpers import superuser_client
from organization.factories import make_facility

ADD_URL = "/admin/access/user/add/"


def change_url(user):
    return f"/admin/access/user/{user.pk}/change/"


def change_form(user, **overrides):
    """What the admin's change form posts for the user, with no PerimeterRole rows."""
    return {
        "username": user.username,
        "is_active": "on",
        "date_joined_0": "2026-12-01",
        "date_joined_1": "10:00:00",
        "perimeter_roles-TOTAL_FORMS": "0",
        "perimeter_roles-INITIAL_FORMS": "0",
        **overrides,
    }


@pytest.mark.django_db
def test_facility_of_an_existing_user_cannot_be_changed_in_admin():
    burgos = make_facility(name="Burgos")
    torrente = make_facility(name="Torrente")
    user = make_user(facility=burgos)

    response = superuser_client(burgos).post(
        change_url(user), change_form(user, facility=torrente.pk, email="nuevo@example.com")
    )

    assert response.status_code == 302
    user.refresh_from_db()
    assert user.email == "nuevo@example.com"  # the form was saved…
    assert user.facility == burgos  # …without its Facility


@pytest.mark.django_db
def test_facility_is_chosen_when_creating_a_user_in_admin():
    burgos = make_facility(name="Burgos")
    torrente = make_facility(name="Torrente")

    response = superuser_client(burgos).post(
        ADD_URL,
        {
            "username": "lucia",
            "facility": torrente.pk,
            "password1": "una-clave-larga-42",
            "password2": "una-clave-larga-42",
        },
    )

    assert response.status_code == 302
    assert User.objects.get(username="lucia").facility == torrente
