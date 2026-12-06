from django.contrib import admin

from organization.models import Facility, Perimeter
from organization.services import create_perimeter


@admin.register(Facility)
class FacilityAdmin(admin.ModelAdmin):
    list_display = ["name", "timezone", "language"]
    search_fields = ["name"]

    def has_delete_permission(self, request, obj=None):
        # Facilities are soft-deleted; a hard delete from the admin is not allowed.
        return False


@admin.register(Perimeter)
class PerimeterAdmin(admin.ModelAdmin):
    list_display = ["name", "facility", "parent"]
    list_filter = ["facility"]
    search_fields = ["name"]
    autocomplete_fields = ["parent"]

    def get_readonly_fields(self, request, obj=None):
        # Moving a Perimeter must also go through the service (ADR 0001);
        # until that operation exists, the tree position is fixed after creation.
        return ["facility", "parent"] if obj else []

    def save_model(self, request, obj, form, change):
        if change:
            super().save_model(request, obj, form, change)
            return
        created = create_perimeter(facility=obj.facility, name=obj.name, parent=obj.parent)
        obj.pk = created.pk

    def has_delete_permission(self, request, obj=None):
        # Perimeters are soft-deleted through the service; no hard delete from the admin.
        return False
