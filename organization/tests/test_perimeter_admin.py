import pytest
from rest_framework.test import APIClient

from access.factories import make_user
from access.tests.helpers import superuser_client
from organization.factories import make_facility, make_perimeter
from organization.models import Perimeter

ADD_URL = "/admin/organization/perimeter/add/"


@pytest.mark.django_db
def test_perimeter_created_in_admin_inherits_its_ancestors_managers_immediately():
    facility = make_facility()
    loncheados = make_perimeter(facility=facility, name="Loncheados")
    ibericos = make_perimeter(parent=loncheados, name="Ibéricos")
    manager = make_user(facility=facility, manager_of=[loncheados])

    response = superuser_client(facility).post(
        ADD_URL, {"facility": facility.pk, "parent": ibericos.pk, "name": "Corte"}
    )
    assert response.status_code == 302
    corte = Perimeter.objects.get(name="Corte")

    api = APIClient()
    api.force_authenticate(manager)
    created = api.post(
        "/api/work-orders/",
        {
            "perimeter": corte.pk,
            "description": "Revisar la sierra",
            "priority": "LOW",
            "due_date": "2026-12-20T10:00:00Z",
        },
        format="json",
    )
    assert created.status_code == 201


@pytest.mark.django_db
def test_admin_rejects_a_parent_from_another_facility():
    burgos = make_facility(name="Burgos")
    torrente = make_facility(name="Torrente")
    foreign_parent = make_perimeter(facility=torrente, name="Envasado")

    response = superuser_client(burgos).post(
        ADD_URL, {"facility": burgos.pk, "parent": foreign_parent.pk, "name": "Corte"}
    )

    assert response.status_code == 200  # form re-rendered with errors
    assert "The parent must belong to the same Facility." in response.content.decode()
    assert not Perimeter.objects.filter(name="Corte").exists()
