"""Concurrent writes on the same Work Order.

Each test holds request A's transaction open (an outer atomic block around it),
sends request B from another thread (its own database connection), waits until
Postgres has B waiting on a lock and only then commits A. That makes the race
deterministic: B always runs its checks while A is in the middle of its write.
"""

import threading
import time

import pytest
from django.db import connection, connections, transaction

from access.factories import make_user
from work_orders.factories import make_work_order
from work_orders.tests.helpers import client_for, detail_url, transitions_url


def send_in_thread(request):
    """Run `request()` in another thread; returns (thread, result dict)."""
    result = {}

    def target():
        try:
            result["response"] = request()
        finally:
            connections.close_all()  # the thread's own connection

    thread = threading.Thread(target=target)
    thread.start()
    return thread, result


def wait_until_a_query_waits_on_a_lock(timeout=5):
    deadline = time.monotonic() + timeout
    with connection.cursor() as cursor:
        while time.monotonic() < deadline:
            cursor.execute("SELECT count(*) FROM pg_locks WHERE NOT granted")
            if cursor.fetchone()[0]:
                return
            time.sleep(0.01)
    raise AssertionError("The concurrent request never waited on a lock.")


def race(first, second):
    """Run `first` and keep its transaction open while `second` hits the same
    row from another connection; commit `first`, then let `second` finish."""
    with transaction.atomic():
        first_response = first()
        thread, result = send_in_thread(second)
        wait_until_a_query_waits_on_a_lock()
    thread.join(timeout=10)
    return first_response, result["response"]


@pytest.mark.django_db(transaction=True)
def test_two_concurrent_transitions_do_not_both_start_the_work_order(perimeter_tree):
    assignee = make_user(facility=perimeter_tree["facility"])
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    def start(user):
        return lambda: client_for(user).post(
            transitions_url(work_order), {"to_status": "IN_PROGRESS"}, format="json"
        )

    first, second = race(start(assignee), start(manager))

    assert first.status_code == 201
    # B re-reads the row once A commits: it is no longer OPEN.
    assert second.status_code == 400
    assert client_for(assignee).get(detail_url(work_order)).json()["status"] == "IN_PROGRESS"


@pytest.mark.django_db(transaction=True)
def test_an_edit_during_a_transition_does_not_undo_the_status(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    first, second = race(
        lambda: client_for(assignee).post(
            transitions_url(work_order), {"to_status": "IN_PROGRESS"}, format="json"
        ),
        lambda: client_for(manager).patch(
            detail_url(work_order), {"description": "Afilar la cuchilla"}, format="json"
        ),
    )

    assert first.status_code == 201
    assert second.status_code == 200
    shown = client_for(manager).get(detail_url(work_order)).json()
    assert shown["status"] == "IN_PROGRESS"
    assert shown["description"] == "Afilar la cuchilla"


@pytest.mark.django_db(transaction=True)
def test_a_work_order_started_during_a_delete_is_not_removed(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    first, second = race(
        lambda: client_for(assignee).post(
            transitions_url(work_order), {"to_status": "IN_PROGRESS"}, format="json"
        ),
        lambda: client_for(manager).delete(detail_url(work_order)),
    )

    assert first.status_code == 201
    # Only an OPEN Work Order can be removed, and once A commits it is IN_PROGRESS.
    assert second.status_code == 400
    assert client_for(manager).get(detail_url(work_order)).json()["status"] == "IN_PROGRESS"


@pytest.mark.django_db(transaction=True)
def test_a_work_order_started_during_an_edit_keeps_its_assignee(perimeter_tree):
    manager = make_user(
        facility=perimeter_tree["facility"], manager_of=[perimeter_tree["loncheados"]]
    )
    assignee = make_user(facility=perimeter_tree["facility"])
    work_order = make_work_order(perimeter=perimeter_tree["corte"], assignee=assignee)

    first, second = race(
        lambda: client_for(assignee).post(
            transitions_url(work_order), {"to_status": "IN_PROGRESS"}, format="json"
        ),
        lambda: client_for(manager).patch(
            detail_url(work_order), {"assignee": None}, format="json"
        ),
    )

    assert first.status_code == 201
    # A started Work Order must keep its Assignee.
    assert second.status_code == 400
    shown = client_for(manager).get(detail_url(work_order, view="table")).json()
    assert shown["status"] == "IN_PROGRESS"
    assert shown["assignee_name"] == assignee.display_name()
