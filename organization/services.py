"""Perimeter service: the only way to change the Perimeter tree (ADR 0001)."""

from django.db import transaction

from organization.models import Facility, Perimeter, PerimeterClosure


@transaction.atomic
def create_perimeter(
    *, facility: Facility, name: str, parent: Perimeter | None = None
) -> Perimeter:
    """Create a Perimeter and its closure rows in the same transaction.

    Raises `ValidationError` if the parent belongs to another Facility.
    """
    perimeter = Perimeter(facility=facility, name=name, parent=parent)
    perimeter.full_clean()
    perimeter.save()

    rows = [PerimeterClosure(ancestor=perimeter, descendant=perimeter, depth=0)]
    if parent is not None:
        rows += [
            PerimeterClosure(
                ancestor_id=link.ancestor_id, descendant=perimeter, depth=link.depth + 1
            )
            for link in PerimeterClosure.objects.filter(descendant=parent)
        ]
    PerimeterClosure.objects.bulk_create(rows)
    return perimeter
