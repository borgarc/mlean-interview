from django.db import models


class ActiveManager(models.Manager):
    """Default manager: hides soft-deleted rows."""

    def get_queryset(self):
        return super().get_queryset().filter(date_removed__isnull=True)


class SoftDeleteModel(models.Model):
    """Abstract base for models that are never physically deleted.

    `objects` excludes removed rows; `all_objects` sees everything. Related-object
    access (e.g. `work_order.perimeter`) goes through Django's base manager, so a
    Work Order still resolves its Perimeter after that Perimeter is removed.
    """

    date_removed = models.DateTimeField(null=True, blank=True, editable=False)

    # Order matters: Django's default manager is the first one declared.
    objects = ActiveManager()
    all_objects = models.Manager()  # noqa: DJ012 (a manager, not a field)

    class Meta:
        abstract = True
