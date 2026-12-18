from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from access.models import PerimeterRole, User


class PerimeterRoleInline(admin.TabularInline):
    model = PerimeterRole
    extra = 0
    autocomplete_fields = ["perimeter"]


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ["username", "email", "facility", "is_facility_admin", "is_staff"]
    list_filter = ["facility", "is_facility_admin", "is_staff"]
    fieldsets = [
        *DjangoUserAdmin.fieldsets,
        ("Facility", {"fields": ["facility", "is_facility_admin"]}),
    ]
    add_fieldsets = [
        (
            None,
            {
                "classes": ["wide"],
                "fields": ["username", "facility", "password1", "password2"],
            },
        ),
    ]

    def get_readonly_fields(self, request, obj=None):
        # The user's roles are on Perimeters of its Facility (PerimeterRole.clean);
        # changing it would leave them on another Facility's tree.
        readonly = super().get_readonly_fields(request, obj)
        return [*readonly, "facility"] if obj else readonly

    def get_inlines(self, request, obj):
        # Roles are validated against the user's Facility, so add them once the user exists.
        return [PerimeterRoleInline] if obj else []


@admin.register(PerimeterRole)
class PerimeterRoleAdmin(admin.ModelAdmin):
    list_display = ["user", "perimeter", "role"]
    list_filter = ["role", "perimeter__facility"]
    autocomplete_fields = ["user", "perimeter"]
