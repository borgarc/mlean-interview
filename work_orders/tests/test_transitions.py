"""Moving a Work Order through its lifecycle with Transitions."""

import pytest

from access.factories import make_user
from organization.factories import make_facility
from work_orders.factories import make_work_order
from work_orders.tests.helpers import client_for, detail_url, transitions_url


@pytest.mark.django_db
def test_assignee_starts_an_open_work_order(perimeter_tree):
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)
    client = client_for(assignee)

    response = client.post(
        transitions_url(work_order),
        {"to_status": "IN_PROGRESS", "comment": "Empiezo con la cuchilla"},
        format="json",
    )

    assert response.status_code == 201, response.json()
    transition = response.json()
    assert transition["from_status"] == "OPEN"
    assert transition["to_status"] == "IN_PROGRESS"
    assert transition["user"] == assignee.pk
    assert transition["comment"] == "Empiezo con la cuchilla"
    assert transition["created_at"]
    assert client.get(detail_url(work_order)).json()["status"] == "IN_PROGRESS"


@pytest.mark.django_db
def test_skipping_a_status_is_rejected(perimeter_tree):
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)
    client = client_for(assignee)

    response = client.post(transitions_url(work_order), {"to_status": "COMPLETED"}, format="json")

    assert response.status_code == 400
    assert "to_status" in response.json()
    assert client.get(detail_url(work_order)).json()["status"] == "OPEN"


@pytest.mark.django_db
def test_starting_requires_an_assignee(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=None)
    client = client_for(manager)

    response = client.post(transitions_url(work_order), {"to_status": "IN_PROGRESS"}, format="json")

    assert response.status_code == 400
    assert "assignee" in response.json()
    assert client.get(detail_url(work_order)).json()["status"] == "OPEN"


@pytest.mark.django_db
def test_operator_who_is_not_the_assignee_cannot_move_it(perimeter_tree):
    operator = make_user(
        facility=perimeter_tree["facility"], operator_of=[perimeter_tree["loncheados"]]
    )
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)
    client = client_for(operator)

    response = client.post(transitions_url(work_order), {"to_status": "IN_PROGRESS"}, format="json")

    assert response.status_code == 403
    assert client.get(detail_url(work_order)).json()["status"] == "OPEN"


@pytest.mark.django_db
def test_manager_of_an_ancestor_completes_it(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(
        perimeter=perimeter_tree["corte"], assignee=assignee, status="IN_PROGRESS"
    )
    client = client_for(manager)

    response = client.post(transitions_url(work_order), {"to_status": "COMPLETED"}, format="json")

    assert response.status_code == 201, response.json()
    assert response.json()["from_status"] == "IN_PROGRESS"
    assert response.json()["user"] == manager.pk
    assert client.get(detail_url(work_order)).json()["status"] == "COMPLETED"


@pytest.mark.django_db
def test_administrator_moves_it_in_any_perimeter_of_their_facility(perimeter_tree, administrator):
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    response = client_for(administrator).post(
        transitions_url(work_order), {"to_status": "IN_PROGRESS"}, format="json"
    )

    assert response.status_code == 201, response.json()
    assert response.json()["user"] == administrator.pk


@pytest.mark.django_db
def test_work_order_out_of_scope_is_not_found(perimeter_tree):
    outsider = make_user(facility=make_facility(), is_facility_admin=True)
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    response = client_for(outsider).post(
        transitions_url(work_order), {"to_status": "IN_PROGRESS"}, format="json"
    )

    assert response.status_code == 404
    assert client_for(assignee).get(detail_url(work_order)).json()["status"] == "OPEN"
