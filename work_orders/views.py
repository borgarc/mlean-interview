from rest_framework import mixins, viewsets
from rest_framework.exceptions import PermissionDenied

from access.permissions import can_manage_perimeter
from work_orders.models import WorkOrder
from work_orders.serializers import WorkOrderSerializer


class WorkOrderViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = WorkOrderSerializer

    def get_queryset(self):
        # Basic Facility scoping only; full per-Perimeter visibility (ADR 0002) comes next.
        return WorkOrder.objects.filter(facility_id=self.request.user.facility_id).order_by(
            "-created_at", "-id"
        )

    def perform_create(self, serializer):
        perimeter = serializer.validated_data["perimeter"]
        if not can_manage_perimeter(self.request.user, perimeter):
            raise PermissionDenied("You are not a Manager of this Perimeter or its ancestors.")
        serializer.save(creator=self.request.user, status=WorkOrder.Status.OPEN)
