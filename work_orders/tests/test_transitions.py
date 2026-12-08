"""Moving a Work Order through its lifecycle with Transitions."""

import pytest
from rest_framework.test import APIClient

from access.factories import make_user
from organization.factories import make_facility
from work_orders.factories import make_work_order
from work_orders.tests.helpers import client_for, detail_url, post_transition, transitions_url


def shown_status(user, work_order):
    return client_for(user).get(detail_url(work_order)).json()["status"]


@pytest.mark.django_db
def test_assignee_starts_an_open_work_order(perimeter_tree):
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    response = post_transition(
        assignee, work_order, "IN_PROGRESS", comment="Empiezo con la cuchilla"
    )

    assert response.status_code == 201, response.json()
    transition = response.json()
    assert transition["from_status"] == "OPEN"
    assert transition["to_status"] == "IN_PROGRESS"
    assert transition["user"] == assignee.pk
    assert transition["comment"] == "Empiezo con la cuchilla"
    assert transition["created_at"]
    assert shown_status(assignee, work_order) == "IN_PROGRESS"


@pytest.mark.django_db
def test_skipping_a_status_is_rejected(perimeter_tree):
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    response = post_transition(assignee, work_order, "COMPLETED")

    assert response.status_code == 400
    assert "to_status" in response.json()
    assert shown_status(assignee, work_order) == "OPEN"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("from_status", "to_status"),
    [
        ("IN_PROGRESS", "OPEN"),  # going back
        ("COMPLETED", "OPEN"),
        ("IN_PROGRESS", "IN_PROGRESS"),  # staying put
        ("VERIFIED", "COMPLETED"),  # VERIFIED is final
    ],
)
def test_transitions_outside_the_lifecycle_are_rejected(perimeter_tree, from_status, to_status):
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(
        perimeter=perimeter_tree["corte"], assignee=assignee, status=from_status
    )

    response = post_transition(assignee, work_order, to_status)

    assert response.status_code == 400
    assert shown_status(assignee, work_order) == from_status


@pytest.mark.django_db
def test_starting_requires_an_assignee(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=None)

    response = post_transition(manager, work_order, "IN_PROGRESS")

    assert response.status_code == 400
    assert "assignee" in response.json()
    assert shown_status(manager, work_order) == "OPEN"


@pytest.mark.django_db
def test_operator_who_is_not_the_assignee_cannot_move_it(perimeter_tree):
    operator = make_user(
        facility=perimeter_tree["facility"], operator_of=[perimeter_tree["loncheados"]]
    )
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    response = post_transition(operator, work_order, "IN_PROGRESS")

    assert response.status_code == 403
    assert shown_status(operator, work_order) == "OPEN"


@pytest.mark.django_db
def test_manager_of_an_ancestor_completes_it(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(
        perimeter=perimeter_tree["corte"], assignee=assignee, status="IN_PROGRESS"
    )

    response = post_transition(manager, work_order, "COMPLETED")

    assert response.status_code == 201, response.json()
    assert response.json()["from_status"] == "IN_PROGRESS"
    assert response.json()["user"] == manager.pk
    assert shown_status(manager, work_order) == "COMPLETED"


@pytest.mark.django_db
def test_administrator_moves_it_in_any_perimeter_of_their_facility(perimeter_tree, administrator):
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    response = post_transition(administrator, work_order, "IN_PROGRESS")

    assert response.status_code == 201, response.json()
    assert response.json()["user"] == administrator.pk


@pytest.mark.django_db
def test_work_order_of_another_facility_is_not_found(perimeter_tree):
    outsider = make_user(facility=make_facility(), is_facility_admin=True)
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    response = post_transition(outsider, work_order, "IN_PROGRESS")

    assert response.status_code == 404
    assert shown_status(assignee, work_order) == "OPEN"


@pytest.mark.django_db
def test_manager_of_a_descendant_cannot_find_a_work_order_above(perimeter_tree):
    # The permission never goes up the tree: a Manager of Corte doesn't see Loncheados.
    manager_of_corte = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["corte"]]
    )
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["loncheados"], assignee=assignee)

    response = post_transition(manager_of_corte, work_order, "IN_PROGRESS")

    assert response.status_code == 404
    assert shown_status(assignee, work_order) == "OPEN"


@pytest.mark.django_db
def test_removed_work_order_is_not_found(perimeter_tree):
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)
    work_order.remove()

    response = post_transition(assignee, work_order, "IN_PROGRESS")

    assert response.status_code == 404


@pytest.mark.django_db
def test_anonymous_user_cannot_move_it(perimeter_tree):
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    # 403 rather than 401: see test_anonymous_user_cannot_use_the_api.
    response = APIClient().post(
        transitions_url(work_order), {"to_status": "IN_PROGRESS"}, format="json"
    )

    assert response.status_code == 403
    assert shown_status(assignee, work_order) == "OPEN"
