import pytest
from django.test import Client
from rest_framework.test import APIClient

from access.factories import make_user
from organization.factories import make_facility, make_perimeter

ADD_URL = "/admin/access/perimeterrole/add/"


def admin_client(facility):
    client = Client()
    client.force_login(make_user(facility=facility, is_staff=True, is_superuser=True))
    return client


def create_work_order_as(user, perimeter):
    api = APIClient()
    api.force_authenticate(user)
    return api.post(
        "/api/work-orders/",
        {
            "perimeter": perimeter.pk,
            "description": "Engrasar la cinta",
            "priority": "MEDIUM",
            "due_date": "2026-12-20T10:00:00Z",
        },
        format="json",
    )


@pytest.mark.django_db
def test_manager_role_assigned_in_admin_lets_the_user_create_work_orders():
    facility = make_facility()
    loncheados = make_perimeter(facility=facility, name="Loncheados")
    corte = make_perimeter(parent=loncheados, name="Corte")
    user = make_user(facility=facility)
    assert create_work_order_as(user, corte).status_code == 403

    response = admin_client(facility).post(
        ADD_URL, {"user": user.pk, "perimeter": loncheados.pk, "role": "MANAGER"}
    )

    assert response.status_code == 302
    assert create_work_order_as(user, corte).status_code == 201


@pytest.mark.django_db
def test_admin_rejects_a_role_on_a_perimeter_of_another_facility():
    burgos = make_facility(name="Burgos")
    torrente = make_facility(name="Torrente")
    foreign_perimeter = make_perimeter(facility=torrente, name="Envasado")
    user = make_user(facility=burgos)

    response = admin_client(burgos).post(
        ADD_URL, {"user": user.pk, "perimeter": foreign_perimeter.pk, "role": "MANAGER"}
    )

    assert response.status_code == 200  # form re-rendered with errors
    assert "The Perimeter must belong to the user&#x27;s Facility." in response.content.decode()
    assert not user.perimeter_roles.exists()
