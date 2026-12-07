"""Who can read which Work Orders (ADR 0002)."""

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from access.factories import make_user
from organization.factories import make_facility, make_perimeter
from work_orders.factories import make_work_order

URL = "/api/work-orders/"


def detail_url(work_order):
    return f"{URL}{work_order.pk}/"


@pytest.fixture
def facility_tree():
    """Loncheados → Ibéricos → Corte, and Charcutería as a separate root."""
    facility = make_facility(name="Campofrío Burgos")
    loncheados = make_perimeter(facility=facility, name="Loncheados")
    ibericos = make_perimeter(facility=facility, name="Ibéricos", parent=loncheados)
    corte = make_perimeter(facility=facility, name="Corte", parent=ibericos)
    charcuteria = make_perimeter(facility=facility, name="Charcutería")
    return {
        "facility": facility,
        "loncheados": loncheados,
        "ibericos": ibericos,
        "corte": corte,
        "charcuteria": charcuteria,
    }


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def listed_ids(user):
    response = client_for(user).get(URL)
    assert response.status_code == 200
    return {wo["id"] for wo in response.json()}


@pytest.mark.django_db
def test_operator_sees_work_orders_of_their_perimeter_and_descendants_only(facility_tree):
    operator = make_user(
        facility=facility_tree["facility"], operator_of=[facility_tree["loncheados"]]
    )
    in_loncheados = make_work_order(perimeter=facility_tree["loncheados"])
    in_ibericos = make_work_order(perimeter=facility_tree["ibericos"])
    in_corte = make_work_order(perimeter=facility_tree["corte"])
    make_work_order(perimeter=facility_tree["charcuteria"])

    assert listed_ids(operator) == {in_loncheados.pk, in_ibericos.pk, in_corte.pk}


@pytest.mark.django_db
def test_manager_sees_work_orders_of_descendants_but_not_of_ancestors(facility_tree):
    manager = make_user(facility=facility_tree["facility"], manager_of=[facility_tree["ibericos"]])
    make_work_order(perimeter=facility_tree["loncheados"])
    in_ibericos = make_work_order(perimeter=facility_tree["ibericos"])
    in_corte = make_work_order(perimeter=facility_tree["corte"])

    assert listed_ids(manager) == {in_ibericos.pk, in_corte.pk}


@pytest.mark.django_db
def test_roles_on_several_ancestors_and_assignment_list_each_work_order_once(facility_tree):
    user = make_user(
        facility=facility_tree["facility"],
        manager_of=[facility_tree["loncheados"]],
        operator_of=[facility_tree["ibericos"]],
    )
    in_corte = make_work_order(perimeter=facility_tree["corte"], assignee=user)

    response = client_for(user).get(URL)

    assert [wo["id"] for wo in response.json()] == [in_corte.pk]


@pytest.mark.django_db
def test_assignee_without_a_role_sees_their_work_order_in_the_list(facility_tree):
    assignee = make_user(facility=facility_tree["facility"])
    assigned = make_work_order(perimeter=facility_tree["corte"], assignee=assignee)
    make_work_order(perimeter=facility_tree["corte"])

    assert listed_ids(assignee) == {assigned.pk}


@pytest.mark.django_db
def test_administrator_sees_every_work_order_of_their_facility_and_none_of_another(
    facility_tree,
):
    administrator = make_user(facility=facility_tree["facility"], is_facility_admin=True)
    in_corte = make_work_order(perimeter=facility_tree["corte"])
    in_charcuteria = make_work_order(perimeter=facility_tree["charcuteria"])
    make_work_order(perimeter=make_perimeter(facility=make_facility(name="Campofrío Torrijos")))

    assert listed_ids(administrator) == {in_corte.pk, in_charcuteria.pk}


@pytest.mark.django_db
def test_assignee_without_a_role_sees_the_detail_of_their_work_order(facility_tree):
    assignee = make_user(facility=facility_tree["facility"])
    assigned = make_work_order(perimeter=facility_tree["corte"], assignee=assignee)

    response = client_for(assignee).get(detail_url(assigned))

    assert response.status_code == 200
    assert response.json()["id"] == assigned.pk
    assert response.json()["assignee"] == assignee.pk


@pytest.mark.django_db
def test_detail_of_an_existing_work_order_outside_the_scope_is_404_not_403(facility_tree):
    operator = make_user(
        facility=facility_tree["facility"], operator_of=[facility_tree["loncheados"]]
    )
    in_charcuteria = make_work_order(perimeter=facility_tree["charcuteria"])
    in_another_facility = make_work_order(
        perimeter=make_perimeter(facility=make_facility(name="Campofrío Torrijos"))
    )
    client = client_for(operator)

    assert client.get(detail_url(in_charcuteria)).status_code == 404
    assert client.get(detail_url(in_another_facility)).status_code == 404


@pytest.mark.django_db
def test_removed_work_order_is_neither_listed_nor_retrievable(facility_tree):
    administrator = make_user(facility=facility_tree["facility"], is_facility_admin=True)
    removed = make_work_order(perimeter=facility_tree["corte"], date_removed=timezone.now())

    assert listed_ids(administrator) == set()
    assert client_for(administrator).get(detail_url(removed)).status_code == 404


@pytest.mark.django_db
def test_anonymous_user_cannot_retrieve_a_work_order(facility_tree):
    work_order = make_work_order(perimeter=facility_tree["corte"])

    # 403 rather than 401: see test_anonymous_user_cannot_use_the_api.
    assert APIClient().get(detail_url(work_order)).status_code == 403
