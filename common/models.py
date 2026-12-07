from django.db import models
from django.utils import timezone


class HardDeleteError(Exception):
    """A soft-deletable row was about to be physically deleted."""


_HARD_DELETE_MESSAGE = "Rows of this model are never physically deleted; use remove()."


class SoftDeleteQuerySet(models.QuerySet):
    def delete(self):
        # Bulk delete runs one SQL DELETE and skips Model.delete(), so block it here too.
        raise HardDeleteError(_HARD_DELETE_MESSAGE)


class ActiveManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    """Default manager: hides soft-deleted rows."""

    def get_queryset(self):
        return super().get_queryset().filter(date_removed__isnull=True)


class SoftDeleteModel(models.Model):
    """Abstract base for models that are never physically deleted.

    `objects` excludes removed rows; `all_objects` sees everything. Related-object
    access (e.g. `work_order.perimeter`) goes through Django's base manager, so a
    Work Order still resolves its Perimeter after that Perimeter is removed.

    `delete()` raises on both the instance and the querysets: the only way to
    remove a row is `remove()`, which keeps it for history.
    """

    date_removed = models.DateTimeField(null=True, blank=True, editable=False)

    # Order matters: Django's default manager is the first one declared.
    objects = ActiveManager()
    all_objects = SoftDeleteQuerySet.as_manager()  # noqa: DJ012 (a manager, not a field)

    class Meta:
        abstract = True

    def remove(self):
        """Soft delete: keep the row, hide it from `objects`."""
        self.date_removed = timezone.now()
        self.save(update_fields=["date_removed"])

    def delete(self, *args, **kwargs):
        raise HardDeleteError(_HARD_DELETE_MESSAGE)
