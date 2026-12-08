"""Editing a Work Order: allowed fields, read-only fields and who may edit."""

from datetime import UTC, datetime

import pytest

from access.factories import make_user
from organization.factories import make_facility
from work_orders.factories import make_work_order
from work_orders.tests.helpers import client_for, detail_url


@pytest.mark.django_db
def test_manager_edits_description_priority_assignee_and_due_date(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], creator=manager)
    client = client_for(manager)

    response = client.patch(
        detail_url(work_order),
        {
            "description": "Afilar la cuchilla",
            "priority": "CRITICAL",
            "assignee": assignee.pk,
            "due_date": "2026-12-24T08:30:00Z",
        },
        format="json",
    )

    assert response.status_code == 200
    shown = client.get(detail_url(work_order, view="expanded")).json()
    assert shown["description"] == "Afilar la cuchilla"
    assert shown["priority"] == "CRITICAL"
    assert shown["assignee"]["id"] == assignee.pk
    assert datetime.fromisoformat(shown["due_date"]) == datetime(2026, 12, 24, 8, 30, tzinfo=UTC)


@pytest.mark.django_db
def test_operator_cannot_edit(perimeter_tree):
    operator = make_user(
        facility=perimeter_tree["facility"], operator_of=[perimeter_tree["loncheados"]]
    )
    work_order = make_work_order(
        perimeter=perimeter_tree["corte"], description="Revisar la loncheadora"
    )
    client = client_for(operator)

    response = client.patch(detail_url(work_order), {"description": "Otra cosa"}, format="json")

    assert response.status_code == 403
    assert client.get(detail_url(work_order)).json()["description"] == "Revisar la loncheadora"


@pytest.mark.django_db
def test_assignee_who_is_not_a_manager_cannot_edit(perimeter_tree):
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    response = client_for(assignee).patch(
        detail_url(work_order), {"priority": "LOW"}, format="json"
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_administrator_edits_in_any_perimeter_of_their_facility(perimeter_tree):
    administrator = make_user(facility=perimeter_tree["facility"], is_facility_admin=True)
    work_order = make_work_order(perimeter=perimeter_tree["corte"])

    response = client_for(administrator).patch(
        detail_url(work_order), {"priority": "HIGH"}, format="json"
    )

    assert response.status_code == 200
    assert response.json()["priority"] == "HIGH"


@pytest.mark.django_db
def test_status_perimeter_and_creator_are_ignored_on_edit(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    impostor = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], creator=manager)
    client = client_for(manager)

    response = client.patch(
        detail_url(work_order),
        {
            "status": "VERIFIED",
            "perimeter": perimeter_tree["loncheados"].pk,
            "creator": impostor.pk,
            "description": "Afilar la cuchilla",
        },
        format="json",
    )

    assert response.status_code == 200
    shown = client.get(detail_url(work_order, view="expanded")).json()
    assert shown["description"] == "Afilar la cuchilla"
    assert shown["status"] == "OPEN"
    assert shown["perimeter"]["id"] == perimeter_tree["corte"].pk
    assert shown["creator"]["id"] == manager.pk


@pytest.mark.django_db
def test_verified_work_order_cannot_be_edited(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    work_order = make_work_order(
        perimeter=perimeter_tree["corte"], status="VERIFIED", description="Revisar la loncheadora"
    )
    client = client_for(manager)

    response = client.patch(detail_url(work_order), {"description": "Otra cosa"}, format="json")

    assert response.status_code == 400
    assert client.get(detail_url(work_order)).json()["description"] == "Revisar la loncheadora"


@pytest.mark.django_db
def test_assignee_of_another_facility_is_rejected_on_edit(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    outsider = make_user(facility=make_facility(name="Campofrío Torrijos"))
    work_order = make_work_order(perimeter=perimeter_tree["corte"])
    client = client_for(manager)

    response = client.patch(detail_url(work_order), {"assignee": outsider.pk}, format="json")

    assert response.status_code == 400
    assert "assignee" in response.json()
    assert client.get(detail_url(work_order, view="expanded")).json()["assignee"] is None


@pytest.mark.django_db
def test_operator_gets_403_even_with_an_invalid_body(perimeter_tree):
    # Permission is checked before the body: a 400 would tell a read-only
    # user how to build a valid edit they are not allowed to make anyway.
    operator = make_user(
        facility=perimeter_tree["facility"], operator_of=[perimeter_tree["loncheados"]]
    )
    work_order = make_work_order(perimeter=perimeter_tree["corte"])

    response = client_for(operator).patch(
        detail_url(work_order), {"priority": "URGENTÍSIMA"}, format="json"
    )

    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["IN_PROGRESS", "COMPLETED"])
def test_started_work_order_cannot_lose_its_assignee(perimeter_tree, status):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(
        perimeter=perimeter_tree["corte"], status=status, assignee=assignee
    )
    client = client_for(manager)

    response = client.patch(detail_url(work_order), {"assignee": None}, format="json")

    assert response.status_code == 400
    assert "assignee" in response.json()
    shown = client.get(detail_url(work_order, view="expanded")).json()
    assert shown["assignee"]["id"] == assignee.pk


@pytest.mark.django_db
def test_open_work_order_can_lose_its_assignee(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    response = client_for(manager).patch(detail_url(work_order), {"assignee": None}, format="json")

    assert response.status_code == 200
    assert response.json()["assignee"] is None
