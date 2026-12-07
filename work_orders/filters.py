from django_filters import rest_framework as filters

from access.models import User
from organization.models import Perimeter, PerimeterClosure
from work_orders.models import WorkOrder


def _facility_users(request):
    return User.objects.filter(facility_id=request.user.facility_id)


def _facility_perimeters(request):
    return Perimeter.objects.filter(facility_id=request.user.facility_id)


class WorkOrderFilter(filters.FilterSet):
    """List filters. They narrow the viewset's queryset, which is already limited
    to what the user can see, so no filter can widen it (ADR 0002).

    An invalid value is a 400. Perimeter and Assignee only accept ids of the user's
    own Facility: another Facility's id answers like a missing one.
    """

    status = filters.MultipleChoiceFilter(choices=WorkOrder.Status.choices)
    priority = filters.ChoiceFilter(choices=WorkOrder.Priority.choices)
    assignee = filters.ModelChoiceFilter(queryset=_facility_users)
    perimeter = filters.ModelChoiceFilter(
        queryset=_facility_perimeters, method="filter_perimeter_and_descendants"
    )
    # ISO 8601 datetimes, both ends inclusive: ?due_date_after=…&due_date_before=…,
    # ?created_after=…&created_before=…
    due_date = filters.IsoDateTimeFromToRangeFilter()
    created = filters.IsoDateTimeFromToRangeFilter(field_name="created_at")

    def filter_perimeter_and_descendants(self, queryset, name, perimeter):
        descendants = PerimeterClosure.objects.filter(ancestor=perimeter).values("descendant_id")
        return queryset.filter(perimeter_id__in=descendants)
