"""?view=list|table|expanded: how much of a Work Order the client gets back."""

from datetime import UTC, datetime

import pytest

from access.factories import make_user
from work_orders.factories import make_work_order
from work_orders.pagination import WorkOrderCursorPagination
from work_orders.tests.helpers import client_for, detail_url, list_url

LIST_FIELDS = {"id", "description", "status", "priority"}
TABLE_FIELDS = LIST_FIELDS | {"due_date", "perimeter_name", "creator_name", "assignee_name"}
EXPANDED_FIELDS = TABLE_FIELDS | {"perimeter", "creator", "assignee"}


@pytest.fixture
def work_order(perimeter_tree):
    """'Cambiar la cuchilla' in Corte, created by Ana Gómez and assigned to lperez,
    a user with no full name."""
    facility = perimeter_tree["facility"]
    return make_work_order(
        perimeter=perimeter_tree["corte"],
        description="Cambiar la cuchilla",
        priority="HIGH",
        due_date=datetime(2026, 12, 20, 10, tzinfo=UTC),
        creator=make_user(
            facility=facility, username="agomez", first_name="Ana", last_name="Gómez"
        ),
        assignee=make_user(facility=facility, username="lperez", email="lperez@example.com"),
    )


@pytest.mark.django_db
@pytest.mark.parametrize("query", ["", "?view=", "?view=list"], ids=["none", "empty", "list"])
def test_detail_without_view_shows_only_the_minimal_fields(administrator, work_order, query):
    response = client_for(administrator).get(f"{detail_url(work_order)}{query}")

    assert response.status_code == 200
    assert response.json() == {
        "id": work_order.pk,
        "description": "Cambiar la cuchilla",
        "status": "OPEN",
        "priority": "HIGH",
    }


@pytest.mark.django_db
def test_table_view_adds_the_due_date_and_the_names(administrator, work_order):
    response = client_for(administrator).get(detail_url(work_order, view="table"))

    assert response.status_code == 200
    assert response.json() == {
        "id": work_order.pk,
        "description": "Cambiar la cuchilla",
        "status": "OPEN",
        "priority": "HIGH",
        "due_date": "2026-12-20T10:00:00Z",
        "perimeter_name": "Corte",
        # Ana has a full name; lperez only has a username.
        "creator_name": "Ana Gómez",
        "assignee_name": "lperez",
    }


@pytest.mark.django_db
def test_expanded_view_nests_the_perimeter_creator_and_assignee(
    perimeter_tree, administrator, work_order
):
    response = client_for(administrator).get(detail_url(work_order, view="expanded"))

    assert response.status_code == 200
    shown = response.json()
    # Everything the table view shows is still there.
    assert shown["perimeter_name"] == "Corte"
    assert shown["due_date"] == "2026-12-20T10:00:00Z"
    assert shown["perimeter"] == {
        "id": perimeter_tree["corte"].pk,
        "name": "Corte",
        "parent": perimeter_tree["corte"].parent_id,
    }
    assert shown["creator"] == {
        "id": work_order.creator_id,
        "username": "agomez",
        "full_name": "Ana Gómez",
        "email": "",
    }
    assert shown["assignee"] == {
        "id": work_order.assignee_id,
        "username": "lperez",
        "full_name": "",
        "email": "lperez@example.com",
    }


@pytest.mark.django_db
def test_expanded_view_shows_a_missing_assignee_as_null(perimeter_tree, administrator):
    unassigned = make_work_order(perimeter=perimeter_tree["corte"])

    shown = client_for(administrator).get(detail_url(unassigned, view="expanded")).json()

    assert shown["assignee"] is None
    assert shown["assignee_name"] is None


@pytest.mark.django_db
@pytest.mark.parametrize("on_detail", [False, True], ids=["list", "detail"])
def test_an_unknown_view_is_a_bad_request(administrator, work_order, on_detail):
    url = detail_url(work_order, view="full") if on_detail else list_url(view="full")

    response = client_for(administrator).get(url)

    assert response.status_code == 400
    assert response.json() == {"view": ["Use one of: list, table, expanded."]}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "view, fields",
    [("list", LIST_FIELDS), ("table", TABLE_FIELDS), ("expanded", EXPANDED_FIELDS)],
)
def test_a_list_page_costs_one_query_whatever_its_size(
    perimeter_tree, django_assert_num_queries, monkeypatch, view, fields
):
    facility = perimeter_tree["facility"]
    manager = make_user(facility=facility, manager_of=[perimeter_tree["loncheados"]])
    for _ in range(5):
        # A different Creator and Assignee each, so a query per row would show.
        make_work_order(perimeter=perimeter_tree["corte"], assignee=make_user(facility=facility))
    client = client_for(manager)

    for page_size in (2, 5):
        monkeypatch.setattr(WorkOrderCursorPagination, "page_size", page_size)
        with django_assert_num_queries(1):
            response = client.get(list_url(view=view))

        page = response.json()["results"]
        assert len(page) == page_size
        assert all(set(work_order) == fields for work_order in page)
