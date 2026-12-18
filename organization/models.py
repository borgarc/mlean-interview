from functools import cache
from zoneinfo import available_timezones

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from common.models import ActiveManager, SoftDeleteModel, SoftDeleteQuerySet


@cache
def _iana_timezones() -> frozenset[str]:
    # available_timezones() rescans the tz database on every call (~16 ms).
    return frozenset(available_timezones())


def validate_timezone(value):
    # Referenced by path from migrations: keep its name and module.
    if value not in _iana_timezones():
        raise ValidationError(f"“{value}” is not a valid IANA timezone (e.g. Europe/Madrid).")


class FacilityScopedQuerySet(models.QuerySet):
    """Rows of a model that belongs to one Facility (a `facility` FK)."""

    def in_facility_of(self, user):
        """Only the rows of the user's own Facility."""
        return self.filter(facility_id=user.facility_id)


class SoftDeleteFacilityScopedQuerySet(FacilityScopedQuerySet, SoftDeleteQuerySet):
    pass


class SoftDeleteFacilityScopedModel(SoftDeleteModel):
    """A soft-deletable model that belongs to one Facility: both managers
    (`objects`, `all_objects`) offer `in_facility_of(user)`."""

    objects = ActiveManager.from_queryset(SoftDeleteFacilityScopedQuerySet)()
    all_objects = SoftDeleteFacilityScopedQuerySet.as_manager()  # noqa: DJ012

    class Meta:
        abstract = True


class Facility(SoftDeleteModel):
    name = models.CharField(max_length=200)
    timezone = models.CharField(max_length=64, default="UTC", validators=[validate_timezone])
    language = models.CharField(max_length=10, choices=settings.LANGUAGES, default="en")

    class Meta:
        verbose_name_plural = "facilities"
        constraints = [
            # choices are only checked by forms/serializers; enforce the set in Postgres too.
            models.CheckConstraint(
                condition=models.Q(language__in=[code for code, _ in settings.LANGUAGES]),
                name="facility_supported_language",
            )
        ]

    def __str__(self):
        return self.name


class Perimeter(SoftDeleteFacilityScopedModel):
    """An area of a Facility, arranged as a parent/child tree.

    Never write `parent` directly: create Perimeters through
    `organization.services.create_perimeter`, which keeps `PerimeterClosure`
    in sync (ADR 0001).
    """

    facility = models.ForeignKey(Facility, on_delete=models.PROTECT, related_name="perimeters")
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    name = models.CharField(max_length=200)

    def __str__(self):
        return self.name

    def clean(self):
        if self.parent_id and self.parent.facility_id != self.facility_id:
            raise ValidationError({"parent": "The parent must belong to the same Facility."})


class PerimeterClosure(models.Model):
    """Every (ancestor, descendant) pair of the Perimeter tree, self-pairs included.

    Two composite indexes, one per question asked of the tree; the FKs' own
    single-column indexes are disabled because these already cover them:
    - "descendants of X" (read scope): unique (ancestor, descendant)
    - "ancestors of X" (write permission): (descendant, ancestor)
    Both include the other column, so lookups are index-only scans.
    """

    ancestor = models.ForeignKey(
        Perimeter, on_delete=models.CASCADE, related_name="descendant_links", db_index=False
    )
    descendant = models.ForeignKey(
        Perimeter, on_delete=models.CASCADE, related_name="ancestor_links", db_index=False
    )
    depth = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["ancestor", "descendant"], name="perimeter_closure_unique_pair"
            )
        ]
        indexes = [
            models.Index(fields=["descendant", "ancestor"], name="perimeter_closure_desc_anc_idx")
        ]

    def __str__(self):
        return f"{self.ancestor_id} → {self.descendant_id} ({self.depth})"

    @staticmethod
    def descendant_ids(ancestors: "Perimeter | models.QuerySet[Perimeter]"):
        """Subquery of the ids of every Perimeter under `ancestors` (one Perimeter
        or a queryset of them), the ancestors themselves included."""
        if isinstance(ancestors, Perimeter):
            links = PerimeterClosure.objects.filter(ancestor=ancestors)
        else:
            links = PerimeterClosure.objects.filter(ancestor__in=ancestors)
        return links.values("descendant_id")
