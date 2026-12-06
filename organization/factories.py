"""Test factories for the organization module."""

from itertools import count

from organization.models import Facility, Perimeter
from organization.services import create_perimeter

_seq = count(1)


def make_facility(**fields) -> Facility:
    fields.setdefault("name", f"Facility {next(_seq)}")
    return Facility.objects.create(**fields)


def make_perimeter(*, facility: Facility | None = None, parent: Perimeter | None = None, name=None):
    """Create a Perimeter through the service, so the closure table is always right."""
    if facility is None:
        facility = parent.facility if parent else make_facility()
    return create_perimeter(
        facility=facility, name=name or f"Perimeter {next(_seq)}", parent=parent
    )
