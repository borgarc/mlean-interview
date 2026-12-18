"""WorkOrder model behaviour below the API."""

import pytest

from work_orders.factories import make_work_order
from work_orders.models import WorkOrder


@pytest.mark.django_db
def test_saving_a_status_change_does_not_read_the_perimeter(
    perimeter_tree, django_assert_num_queries
):
    # Fresh from the database, as a Transition gets it: the Perimeter isn't loaded.
    work_order = WorkOrder.objects.get(pk=make_work_order(perimeter=perimeter_tree["corte"]).pk)
    work_order.status = WorkOrder.Status.IN_PROGRESS

    with django_assert_num_queries(1):  # the UPDATE alone
        work_order.save(update_fields=["status", "updated_at"])


@pytest.mark.django_db
def test_a_new_work_order_takes_the_facility_of_its_perimeter(perimeter_tree):
    work_order = make_work_order(perimeter=perimeter_tree["corte"])

    assert WorkOrder.objects.get(pk=work_order.pk).facility == perimeter_tree["facility"]
