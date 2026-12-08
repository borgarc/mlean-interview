"""Listing Work Orders: cursor pagination, ordering and filters."""

from datetime import UTC, datetime

import pytest

from access.factories import make_user
from organization.factories import make_facility, make_perimeter
from work_orders.factories import make_work_order
from work_orders.models import WorkOrder
from work_orders.pagination import WorkOrderCursorPagination
from work_orders.tests.helpers import URL, client_for, detail_url, listed_ids, results


@pytest.fixture
def small_pages(monkeypatch):
    monkeypatch.setattr(WorkOrderCursorPagination, "page_size", 2)


@pytest.fixture
def administrator(perimeter_tree):
    return make_user(facility=perimeter_tree["facility"], is_facility_admin=True)


def walk(client, url, direction="next", max_pages=100):
    """Follow the cursor links from `url`; return the ids of every page in order."""
    pages = []
    while url:
        assert len(pages) < max_pages, "the cursor never reaches the end"
        response = client.get(url)
        pages.append([wo["id"] for wo in results(response)])
        url = response.json()[direction]
    return pages


def backdate(work_order, created_at):
    # created_at is auto_now_add: set it afterwards to build ties and gaps.
    WorkOrder.objects.filter(pk=work_order.pk).update(created_at=created_at)
    return work_order


@pytest.mark.django_db
def test_list_is_a_cursor_page_with_next_and_previous_but_no_count(perimeter_tree, administrator):
    work_order = make_work_order(perimeter=perimeter_tree["corte"])

    page = client_for(administrator).get(URL).json()

    assert page == {"next": None, "previous": None, "results": [page["results"][0]]}
    assert page["results"][0]["id"] == work_order.pk


@pytest.mark.django_db
def test_pages_go_newest_first_with_id_breaking_ties_and_previous_walks_back(
    perimeter_tree, administrator, small_pages
):
    monday = datetime(2026, 12, 7, 9, tzinfo=UTC)
    tuesday = datetime(2026, 12, 8, 9, tzinfo=UTC)
    oldest = backdate(make_work_order(perimeter=perimeter_tree["corte"]), monday)
    tied_low = backdate(make_work_order(perimeter=perimeter_tree["corte"]), tuesday)
    tied_mid = backdate(make_work_order(perimeter=perimeter_tree["corte"]), tuesday)
    tied_high = backdate(make_work_order(perimeter=perimeter_tree["corte"]), tuesday)
    client = client_for(administrator)

    forward = walk(client, URL)

    assert forward == [[tied_high.pk, tied_mid.pk], [tied_low.pk, oldest.pk]]
    last_page_url = client.get(client.get(URL).json()["next"]).json()["previous"]
    assert walk(client, last_page_url, "previous") == [[tied_high.pk, tied_mid.pk]]


@pytest.mark.django_db
def test_ordering_by_due_date_lists_the_soonest_first_with_id_breaking_ties(
    perimeter_tree, administrator, small_pages
):
    friday = datetime(2026, 12, 11, 10, tzinfo=UTC)
    monday = datetime(2026, 12, 14, 10, tzinfo=UTC)
    due_monday = make_work_order(perimeter=perimeter_tree["corte"], due_date=monday)
    due_friday_low = make_work_order(perimeter=perimeter_tree["corte"], due_date=friday)
    due_friday_high = make_work_order(perimeter=perimeter_tree["corte"], due_date=friday)

    pages = walk(client_for(administrator), f"{URL}?ordering=due_date")

    assert pages == [[due_friday_low.pk, due_friday_high.pk], [due_monday.pk]]


@pytest.mark.django_db
def test_ordering_by_due_date_lists_each_work_order_once_when_over_a_thousand_share_it(
    perimeter_tree, administrator
):
    # A typical batch: a whole plan created with the same due date. More ties than
    # DRF's stock cursor can skip with its offset (capped at 1,000).
    corte = perimeter_tree["corte"]
    friday = datetime(2026, 12, 11, 10, tzinfo=UTC)
    WorkOrder.objects.bulk_create(
        WorkOrder(
            perimeter=corte,
            facility=corte.facility,
            creator=administrator,
            description="Revisar cuchillas",
            priority=WorkOrder.Priority.LOW,
            due_date=friday,
        )
        for _ in range(1100)
    )

    pages = walk(client_for(administrator), f"{URL}?ordering=due_date")

    listed = [pk for page in pages for pk in page]
    assert listed == sorted(WorkOrder.objects.values_list("pk", flat=True))


@pytest.mark.django_db
def test_filter_by_several_statuses(perimeter_tree, administrator):
    corte = perimeter_tree["corte"]
    open_ = make_work_order(perimeter=corte, status=WorkOrder.Status.OPEN)
    in_progress = make_work_order(perimeter=corte, status=WorkOrder.Status.IN_PROGRESS)
    make_work_order(perimeter=corte, status=WorkOrder.Status.VERIFIED)

    listed = listed_ids(administrator, "status=OPEN&status=IN_PROGRESS")

    assert listed == {open_.pk, in_progress.pk}


@pytest.mark.django_db
def test_filter_by_priority(perimeter_tree, administrator):
    critical = make_work_order(
        perimeter=perimeter_tree["corte"], priority=WorkOrder.Priority.CRITICAL
    )
    make_work_order(perimeter=perimeter_tree["corte"], priority=WorkOrder.Priority.LOW)

    assert listed_ids(administrator, "priority=CRITICAL") == {critical.pk}


@pytest.mark.django_db
def test_filter_by_assignee(perimeter_tree, administrator):
    assignee = make_user(facility=perimeter_tree["facility"])
    assigned = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)
    make_work_order(perimeter=perimeter_tree["corte"], assignee=administrator)
    make_work_order(perimeter=perimeter_tree["corte"])

    assert listed_ids(administrator, f"assignee={assignee.pk}") == {assigned.pk}


@pytest.mark.django_db
def test_filter_by_perimeter_includes_its_descendants(perimeter_tree, administrator):
    facility = perimeter_tree["facility"]
    in_loncheados = make_work_order(perimeter=perimeter_tree["loncheados"])
    in_corte = make_work_order(perimeter=perimeter_tree["corte"])
    make_work_order(perimeter=make_perimeter(facility=facility, name="Charcutería"))

    listed = listed_ids(administrator, f"perimeter={perimeter_tree['loncheados'].pk}")

    assert listed == {in_loncheados.pk, in_corte.pk}


@pytest.mark.django_db
def test_filter_by_due_date_range(perimeter_tree, administrator):
    corte = perimeter_tree["corte"]
    make_work_order(perimeter=corte, due_date=datetime(2026, 12, 6, 23, tzinfo=UTC))
    due_monday = make_work_order(perimeter=corte, due_date=datetime(2026, 12, 7, 9, tzinfo=UTC))
    due_friday = make_work_order(perimeter=corte, due_date=datetime(2026, 12, 11, 18, tzinfo=UTC))
    make_work_order(perimeter=corte, due_date=datetime(2026, 12, 14, 9, tzinfo=UTC))

    listed = listed_ids(
        administrator, "due_date_after=2026-12-07T00:00:00Z&due_date_before=2026-12-12T00:00:00Z"
    )

    assert listed == {due_monday.pk, due_friday.pk}


@pytest.mark.django_db
def test_filter_by_creation_range(perimeter_tree, administrator):
    corte = perimeter_tree["corte"]
    backdate(make_work_order(perimeter=corte), datetime(2026, 11, 30, 23, tzinfo=UTC))
    in_range = backdate(make_work_order(perimeter=corte), datetime(2026, 12, 3, tzinfo=UTC))
    backdate(make_work_order(perimeter=corte), datetime(2026, 12, 8, tzinfo=UTC))

    listed = listed_ids(
        administrator, "created_after=2026-12-01T00:00:00Z&created_before=2026-12-07T23:59:59Z"
    )

    assert listed == {in_range.pk}


@pytest.mark.django_db
def test_filters_never_widen_what_the_user_can_see(perimeter_tree):
    # Operator of Corte only: Loncheados (its ancestor) is out of scope.
    operator = make_user(facility=perimeter_tree["facility"], operator_of=[perimeter_tree["corte"]])
    colleague = make_user(facility=perimeter_tree["facility"])
    in_corte = make_work_order(perimeter=perimeter_tree["corte"], assignee=colleague)
    make_work_order(perimeter=perimeter_tree["loncheados"], assignee=colleague)

    by_ancestor = listed_ids(operator, f"perimeter={perimeter_tree['loncheados'].pk}")
    by_assignee = listed_ids(operator, f"assignee={colleague.pk}")

    assert by_ancestor == {in_corte.pk}
    assert by_assignee == {in_corte.pk}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "query",
    [
        "status=FOO",
        "priority=URGENT",
        "perimeter=999999",
        "perimeter={other_perimeter}",
        "assignee=999999",
        "assignee={other_user}",
        "due_date_after=next-monday",
        "created_before=2026-13-01T00:00:00Z",
        "ordering=priority",
    ],
)
def test_an_invalid_filter_or_ordering_is_rejected_with_400(administrator, query):
    # Another Facility's Perimeter or user answers like a missing id: no leak.
    other_facility = make_facility(name="Campofrío Torrijos")
    query = query.format(
        other_perimeter=make_perimeter(facility=other_facility).pk,
        other_user=make_user(facility=other_facility).pk,
    )

    response = client_for(administrator).get(f"{URL}?{query}")

    assert response.status_code == 400


@pytest.mark.django_db
def test_list_filters_do_not_apply_to_the_detail(perimeter_tree, administrator):
    work_order = make_work_order(perimeter=perimeter_tree["corte"], status=WorkOrder.Status.OPEN)

    response = client_for(administrator).get(f"{detail_url(work_order)}?status=VERIFIED")

    assert response.status_code == 200


@pytest.mark.django_db
def test_a_tampered_cursor_is_rejected_with_400(administrator):
    response = client_for(administrator).get(f"{URL}?cursor=not-a-cursor")

    assert response.status_code == 400


@pytest.mark.django_db
def test_a_cursor_reused_with_another_ordering_is_rejected_with_400(
    perimeter_tree, administrator, small_pages
):
    for _ in range(3):
        make_work_order(perimeter=perimeter_tree["corte"])
    client = client_for(administrator)
    newest_first_next = client.get(URL).json()["next"]

    response = client.get(f"{newest_first_next}&ordering=due_date")

    assert response.status_code == 400


@pytest.mark.django_db
def test_the_cursor_links_keep_the_filters(perimeter_tree, administrator, small_pages):
    corte = perimeter_tree["corte"]
    oldest = make_work_order(perimeter=corte, status=WorkOrder.Status.OPEN)
    # Past the first page's boundary: only the filter keeps it off the second page.
    make_work_order(perimeter=corte, status=WorkOrder.Status.VERIFIED)
    middle = make_work_order(perimeter=corte, status=WorkOrder.Status.OPEN)
    newest = make_work_order(perimeter=corte, status=WorkOrder.Status.OPEN)

    pages = walk(client_for(administrator), f"{URL}?status=OPEN")

    assert pages == [[newest.pk, middle.pk], [oldest.pk]]


@pytest.mark.django_db
def test_newest_first_can_also_be_asked_for_explicitly(perimeter_tree, administrator):
    older = make_work_order(perimeter=perimeter_tree["corte"])
    newer = make_work_order(perimeter=perimeter_tree["corte"])

    listed = results(client_for(administrator).get(f"{URL}?ordering=-created_at"))

    assert [wo["id"] for wo in listed] == [newer.pk, older.pk]
