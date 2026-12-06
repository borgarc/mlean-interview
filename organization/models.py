from zoneinfo import available_timezones

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from common.models import SoftDeleteModel


def validate_timezone(value):
    if value not in available_timezones():
        raise ValidationError(f"“{value}” is not a valid IANA timezone (e.g. Europe/Madrid).")


class Facility(SoftDeleteModel):
    name = models.CharField(max_length=200)
    timezone = models.CharField(max_length=64, default="UTC", validators=[validate_timezone])
    language = models.CharField(max_length=10, choices=settings.LANGUAGES, default="en")

    class Meta:
        verbose_name_plural = "facilities"

    def __str__(self):
        return self.name


class Perimeter(SoftDeleteModel):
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
    """Every (ancestor, descendant) pair of the Perimeter tree, self-pairs included."""

    ancestor = models.ForeignKey(
        Perimeter, on_delete=models.CASCADE, related_name="descendant_links"
    )
    descendant = models.ForeignKey(
        Perimeter, on_delete=models.CASCADE, related_name="ancestor_links"
    )
    depth = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["ancestor", "descendant"], name="perimeter_closure_unique_pair"
            )
        ]
        indexes = [models.Index(fields=["descendant"], name="perimeter_closure_desc_idx")]

    def __str__(self):
        return f"{self.ancestor_id} → {self.descendant_id} ({self.depth})"
