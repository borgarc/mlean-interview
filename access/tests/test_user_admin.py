import pytest
from django.test import Client

from access.factories import make_user
from organization.factories import make_facility

ADD_URL = "/admin/access/user/add/"


def change_url(user):
    return f"/admin/access/user/{user.pk}/change/"


def admin_client(facility):
    client = Client()
    client.force_login(make_user(facility=facility, is_staff=True, is_superuser=True))
    return client


@pytest.mark.django_db
def test_facility_of_an_existing_user_is_read_only_in_admin():
    # Its roles belong to Perimeters of that Facility: changing it would leave
    # them pointing at another Facility's tree.
    burgos = make_facility(name="Campofrío Burgos")
    user = make_user(facility=burgos)

    response = admin_client(burgos).get(change_url(user))

    assert response.status_code == 200
    page = response.content.decode()
    assert 'name="facility"' not in page
    assert "Campofrío Burgos" in page


@pytest.mark.django_db
def test_facility_is_chosen_when_creating_a_user_in_admin():
    burgos = make_facility(name="Campofrío Burgos")

    response = admin_client(burgos).get(ADD_URL)

    assert response.status_code == 200
    assert 'name="facility"' in response.content.decode()
