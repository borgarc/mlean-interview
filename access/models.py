from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import models

from organization.models import FacilityScopedQuerySet


class UserManager(DjangoUserManager.from_queryset(FacilityScopedQuerySet)):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # `createsuperuser` passes ForeignKey REQUIRED_FIELDS as the raw id
        # (e.g. facility="1"), not as an instance.
        facility = extra_fields.get("facility")
        if facility is not None and not isinstance(facility, models.Model):
            extra_fields["facility_id"] = extra_fields.pop("facility")
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    """Every user belongs to exactly one Facility; their roles live inside it."""

    facility = models.ForeignKey(
        "organization.Facility", on_delete=models.PROTECT, related_name="users"
    )
    is_facility_admin = models.BooleanField(
        "Administrator",
        default=False,
        help_text="Access to every Perimeter of the user's Facility.",
    )

    REQUIRED_FIELDS = ["email", "facility"]

    objects = UserManager()

    def display_name(self):
        """How the user is shown in a table: full name, or username if it is blank."""
        return self.get_full_name() or self.username


# Module level (not nested in PerimeterRole) so PerimeterRole.Meta can reference it;
# exposed as PerimeterRole.Role.
class Role(models.TextChoices):
    OPERATOR = "OPERATOR", "Operator"
    MANAGER = "MANAGER", "Manager"


class PerimeterRole(models.Model):
    Role = Role

    # No single-column index on `user`: the unique (user, perimeter) index starts with it.
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="perimeter_roles", db_index=False
    )
    perimeter = models.ForeignKey(
        "organization.Perimeter", on_delete=models.CASCADE, related_name="roles"
    )
    role = models.CharField(max_length=16, choices=Role.choices)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "perimeter"], name="perimeter_role_unique_user"
            ),
            models.CheckConstraint(
                condition=models.Q(role__in=Role.values), name="perimeter_role_valid_role"
            ),
        ]

    def __str__(self):
        return f"{self.user} · {self.get_role_display()} · {self.perimeter}"

    def clean(self):
        try:
            user, perimeter = self.user, self.perimeter
        except ObjectDoesNotExist:
            return  # missing fields are reported by field validation
        if user.facility_id != perimeter.facility_id:
            raise ValidationError(
                {"perimeter": "The Perimeter must belong to the user's Facility."}
            )
