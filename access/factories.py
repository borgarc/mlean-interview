"""Test factories for the access module."""

from collections.abc import Iterable
from itertools import count

from access.models import PerimeterRole, User
from organization.factories import make_facility
from organization.models import Facility, Perimeter

_seq = count(1)


def make_user(
    *,
    facility: Facility | None = None,
    manager_of: Iterable[Perimeter] = (),
    operator_of: Iterable[Perimeter] = (),
    **fields,
) -> User:
    fields.setdefault("username", f"user{next(_seq)}")
    user = User.objects.create_user(facility=facility or make_facility(), **fields)
    for perimeter in manager_of:
        PerimeterRole.objects.create(
            user=user, perimeter=perimeter, role=PerimeterRole.Role.MANAGER
        )
    for perimeter in operator_of:
        PerimeterRole.objects.create(
            user=user, perimeter=perimeter, role=PerimeterRole.Role.OPERATOR
        )
    return user
