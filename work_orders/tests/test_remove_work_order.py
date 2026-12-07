"""Removing a Work Order: only while OPEN, only by a Manager or the Administrator."""

import pytest

from access.factories import make_user
from work_orders.factories import make_work_order
from work_orders.tests.helpers import URL, client_for, detail_url, results


@pytest.mark.django_db
def test_manager_removes_an_open_work_order(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    work_order = make_work_order(perimeter=perimeter_tree["corte"])
    client = client_for(manager)

    response = client.delete(detail_url(work_order))

    assert response.status_code == 204
    assert client.get(detail_url(work_order)).status_code == 404
    assert results(client.get(URL)) == []


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["IN_PROGRESS", "COMPLETED", "VERIFIED"])
def test_started_work_order_cannot_be_removed(perimeter_tree, status):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    work_order = make_work_order(perimeter=perimeter_tree["corte"], status=status)
    client = client_for(manager)

    response = client.delete(detail_url(work_order))

    assert response.status_code == 400
    assert client.get(detail_url(work_order)).status_code == 200


@pytest.mark.django_db
def test_operator_cannot_remove(perimeter_tree):
    operator = make_user(
        facility=perimeter_tree["facility"], operator_of=[perimeter_tree["loncheados"]]
    )
    work_order = make_work_order(perimeter=perimeter_tree["corte"])
    client = client_for(operator)

    response = client.delete(detail_url(work_order))

    assert response.status_code == 403
    assert client.get(detail_url(work_order)).status_code == 200


@pytest.mark.django_db
def test_assignee_who_is_not_a_manager_cannot_remove(perimeter_tree):
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    response = client_for(assignee).delete(detail_url(work_order))

    assert response.status_code == 403


@pytest.mark.django_db
def test_administrator_removes_in_any_perimeter_of_their_facility(perimeter_tree):
    administrator = make_user(facility=perimeter_tree["facility"], is_facility_admin=True)
    work_order = make_work_order(perimeter=perimeter_tree["corte"])
    client = client_for(administrator)

    response = client.delete(detail_url(work_order))

    assert response.status_code == 204
    assert client.get(detail_url(work_order)).status_code == 404


@pytest.mark.django_db
def test_operator_gets_403_even_when_the_work_order_is_started(perimeter_tree):
    operator = make_user(
        facility=perimeter_tree["facility"], operator_of=[perimeter_tree["loncheados"]]
    )
    work_order = make_work_order(perimeter=perimeter_tree["corte"], status="IN_PROGRESS")

    response = client_for(operator).delete(detail_url(work_order))

    assert response.status_code == 403
