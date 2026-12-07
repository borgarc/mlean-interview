"""Test factories for the work_orders module."""

from datetime import UTC, datetime

from access.factories import make_user
from access.models import User
from organization.models import Perimeter
from work_orders.models import WorkOrder


def make_work_order(*, perimeter: Perimeter, creator: User | None = None, **fields) -> WorkOrder:
    fields.setdefault("description", "Revisar la loncheadora")
    fields.setdefault("priority", WorkOrder.Priority.MEDIUM)
    fields.setdefault("due_date", datetime(2026, 12, 20, 10, tzinfo=UTC))
    return WorkOrder.objects.create(
        perimeter=perimeter,
        creator=creator or make_user(facility=perimeter.facility),
        **fields,
    )
