"""Closed sets (choices) are enforced by Postgres too, not only by forms/serializers.

Writes like `update()` or `bulk_create()` (the seed) skip Django's validation,
so the database must reject values outside the set.
"""

import pytest
from django.db import IntegrityError

from access.factories import make_user
from access.models import PerimeterRole
from organization.factories import make_facility, make_perimeter
from organization.models import Facility
from work_orders.models import WorkOrder


def make_work_order():
    perimeter = make_perimeter()
    return WorkOrder.objects.create(
        perimeter=perimeter,
        description="Revisar la envasadora",
        priority=WorkOrder.Priority.LOW,
        due_date="2026-12-20T10:00:00Z",
        creator=make_user(facility=perimeter.facility),
    )


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["status", "priority"])
def test_database_rejects_unknown_work_order_status_and_priority(field):
    work_order = make_work_order()

    with pytest.raises(IntegrityError):
        WorkOrder.objects.filter(pk=work_order.pk).update(**{field: "BLOCKED"})


@pytest.mark.django_db
def test_database_rejects_unknown_role():
    perimeter = make_perimeter()
    role = PerimeterRole.objects.create(
        user=make_user(facility=perimeter.facility),
        perimeter=perimeter,
        role=PerimeterRole.Role.OPERATOR,
    )

    with pytest.raises(IntegrityError):
        PerimeterRole.objects.filter(pk=role.pk).update(role="VIEWER")


@pytest.mark.django_db
def test_database_rejects_unsupported_facility_language():
    facility = make_facility()

    with pytest.raises(IntegrityError):
        Facility.objects.filter(pk=facility.pk).update(language="ja")
