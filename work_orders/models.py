from django.conf import settings
from django.db import models

from common.models import SoftDeleteModel


class WorkOrder(SoftDeleteModel):
    class Priority(models.TextChoices):
        LOW = "LOW"
        MEDIUM = "MEDIUM"
        HIGH = "HIGH"
        CRITICAL = "CRITICAL"

    class Status(models.TextChoices):
        OPEN = "OPEN"
        IN_PROGRESS = "IN_PROGRESS"
        COMPLETED = "COMPLETED"
        VERIFIED = "VERIFIED"

    perimeter = models.ForeignKey(
        "organization.Perimeter", on_delete=models.PROTECT, related_name="work_orders"
    )
    # Denormalized from `perimeter`. Safe because a Work Order's Perimeter never changes.
    facility = models.ForeignKey(
        "organization.Facility",
        on_delete=models.PROTECT,
        related_name="work_orders",
        editable=False,
    )
    description = models.TextField()
    priority = models.CharField(max_length=16, choices=Priority.choices)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assigned_work_orders",
    )
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_work_orders"
    )
    due_date = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    alerted_at = models.DateTimeField(null=True, blank=True, editable=False)

    def __str__(self):
        return f"#{self.pk} {self.description[:40]}"

    def save(self, *args, **kwargs):
        self.facility_id = self.perimeter.facility_id
        super().save(*args, **kwargs)
