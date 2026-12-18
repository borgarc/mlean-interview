from datetime import UTC, datetime

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from access.factories import make_user
from organization.factories import make_facility, make_perimeter
from work_orders.tests.helpers import URL, client_for, list_url, results


def payload(perimeter, **overrides):
    return {
        "perimeter": perimeter.pk,
        "description": "Cambiar la cuchilla de la loncheadora",
        "priority": "HIGH",
        "due_date": "2026-12-20T10:00:00Z",
        **overrides,
    }


@pytest.mark.django_db
def test_manager_creates_work_order_in_descendant_and_sees_it_in_the_list(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    client = client_for(manager)

    created = client.post(URL, payload(perimeter_tree["corte"]), format="json")

    assert created.status_code == 201
    listed = results(client.get(list_url(view="expanded")))
    assert [wo["id"] for wo in listed] == [created.json()["id"]]
    work_order = listed[0]
    assert work_order["perimeter"]["id"] == perimeter_tree["corte"].pk
    assert work_order["description"] == "Cambiar la cuchilla de la loncheadora"
    assert work_order["priority"] == "HIGH"
    assert work_order["status"] == "OPEN"
    assert work_order["creator"]["id"] == manager.pk
    assert work_order["assignee"] is None
    assert datetime.fromisoformat(work_order["due_date"]) == datetime(2026, 12, 20, 10, tzinfo=UTC)


@pytest.mark.django_db
def test_manager_cannot_create_work_order_in_an_ancestor(perimeter_tree):
    manager = make_user(facility=perimeter_tree["facility"], manager_of=[perimeter_tree["corte"]])

    response = client_for(manager).post(URL, payload(perimeter_tree["loncheados"]), format="json")

    assert response.status_code == 403
    assert results(client_for(manager).get(URL)) == []


@pytest.mark.django_db
def test_operator_cannot_create_work_order(perimeter_tree):
    operator = make_user(
        facility=perimeter_tree["facility"], operator_of=[perimeter_tree["loncheados"]]
    )

    response = client_for(operator).post(URL, payload(perimeter_tree["corte"]), format="json")

    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize(
    "body",
    [{}, {"perimeter": "not-an-id", "priority": "URGENTISIMA"}],
    ids=["empty", "invalid"],
)
def test_operator_gets_403_even_with_an_invalid_body(perimeter_tree, body):
    operator = make_user(
        facility=perimeter_tree["facility"], operator_of=[perimeter_tree["loncheados"]]
    )

    response = client_for(operator).post(URL, body, format="json")

    assert response.status_code == 403


@pytest.mark.django_db
def test_manager_only_in_another_facility_gets_403_even_with_an_invalid_body(perimeter_tree):
    # A leftover role from before the user's Facility was fixed in the admin (story 13).
    envasado = make_perimeter(facility=make_facility(name="Torrente"), name="Envasado")
    user = make_user(facility=perimeter_tree["facility"], manager_of=[envasado])

    response = client_for(user).post(URL, {}, format="json")

    assert response.status_code == 403


@pytest.mark.django_db
def test_administrator_with_an_invalid_body_gets_400(administrator):
    response = client_for(administrator).post(URL, {}, format="json")

    assert response.status_code == 400
    assert "perimeter" in response.json()


@pytest.mark.django_db
def test_manager_with_an_invalid_body_gets_400(perimeter_tree):
    manager = make_user(facility=perimeter_tree["facility"], manager_of=[perimeter_tree["corte"]])

    response = client_for(manager).post(URL, {}, format="json")

    assert response.status_code == 400
    assert "perimeter" in response.json()


@pytest.mark.django_db
def test_status_and_creator_are_set_by_the_server_whatever_the_body_says(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    impostor = make_user(facility=perimeter_tree["facility"])

    response = client_for(manager).post(
        URL,
        payload(perimeter_tree["corte"], status="VERIFIED", creator=impostor.pk),
        format="json",
    )

    assert response.status_code == 201
    assert response.json()["status"] == "OPEN"
    assert response.json()["creator"] == manager.pk


@pytest.mark.django_db
def test_manager_can_set_an_assignee_on_creation(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    assignee = make_user(facility=perimeter_tree["facility"])

    response = client_for(manager).post(
        URL, payload(perimeter_tree["corte"], assignee=assignee.pk), format="json"
    )

    assert response.status_code == 201
    listed = results(client_for(manager).get(list_url(view="expanded")))
    assert listed[0]["assignee"]["id"] == assignee.pk


@pytest.mark.django_db
def test_anonymous_user_cannot_use_the_api():
    # SessionAuthentication is DRF's first default class and sends no
    # WWW-Authenticate header, so DRF answers 403 rather than 401.
    assert APIClient().get(URL).status_code == 403


@pytest.mark.django_db
def test_cannot_create_work_order_in_a_removed_perimeter(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    corte = perimeter_tree["corte"]
    corte.date_removed = timezone.now()
    corte.save()

    response = client_for(manager).post(URL, payload(corte), format="json")

    assert response.status_code == 400
    assert "perimeter" in response.json()


@pytest.mark.django_db
def test_perimeter_of_another_facility_is_rejected_as_if_it_did_not_exist(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    envasado = make_perimeter(facility=make_facility(name="Campofrío Torrijos"), name="Envasado")
    client = client_for(manager)

    foreign = client.post(URL, payload(envasado), format="json")
    missing = client.post(
        URL, {**payload(envasado), "perimeter": envasado.pk + 1000}, format="json"
    )

    # 400 (body validation), not 404: the URL is fine, a field is not. The error
    # only differs from a missing id by the number, so the Perimeter's existence leaks nothing.
    assert foreign.status_code == 400
    assert foreign.json()["perimeter"] == [f'Invalid pk "{envasado.pk}" - object does not exist.']
    assert missing.json()["perimeter"] == [
        f'Invalid pk "{envasado.pk + 1000}" - object does not exist.'
    ]


@pytest.mark.django_db
def test_assignee_of_another_facility_is_rejected_on_creation(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    outsider = make_user(facility=make_facility(name="Campofrío Torrijos"))

    response = client_for(manager).post(
        URL, payload(perimeter_tree["corte"], assignee=outsider.pk), format="json"
    )

    assert response.status_code == 400
    assert "assignee" in response.json()
    assert results(client_for(manager).get(URL)) == []


@pytest.mark.django_db
def test_administrator_creates_in_any_perimeter_of_their_facility(perimeter_tree):
    administrator = make_user(facility=perimeter_tree["facility"], is_facility_admin=True)

    response = client_for(administrator).post(URL, payload(perimeter_tree["corte"]), format="json")

    assert response.status_code == 201
    assert response.json()["creator"] == administrator.pk
