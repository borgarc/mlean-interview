from django.db.models import Q
from rest_framework import mixins, viewsets
from rest_framework.exceptions import PermissionDenied

from access.permissions import can_manage_perimeter
from organization.models import PerimeterClosure
from work_orders.models import WorkOrder
from work_orders.serializers import WorkOrderSerializer


class WorkOrderViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = WorkOrderSerializer

    def get_queryset(self):
        user = self.request.user
        facility_work_orders = WorkOrder.objects.filter(facility_id=user.facility_id).order_by(
            "-created_at", "-id"
        )
        if user.is_facility_admin:
            return facility_work_orders
        # Subquery rather than a join, so a user with roles on several ancestors
        # of the same Perimeter doesn't get duplicated rows.
        visible_perimeters = PerimeterClosure.objects.filter(ancestor__roles__user=user).values(
            "descendant_id"
        )
        return facility_work_orders.filter(
            Q(perimeter_id__in=visible_perimeters) | Q(assignee=user)
        )

    def perform_create(self, serializer):
        perimeter = serializer.validated_data["perimeter"]
        if not can_manage_perimeter(self.request.user, perimeter):
            raise PermissionDenied("You are not a Manager of this Perimeter or its ancestors.")
        serializer.save(creator=self.request.user, status=WorkOrder.Status.OPEN)
