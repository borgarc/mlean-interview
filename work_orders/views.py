from rest_framework import mixins, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError

from access.permissions import can_manage_perimeter, visible_work_orders
from work_orders.models import WorkOrder
from work_orders.serializers import WorkOrderSerializer


class WorkOrderViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = WorkOrderSerializer

    def get_queryset(self):
        return visible_work_orders(self.request.user).order_by("-created_at", "-id")

    def perform_create(self, serializer):
        self._require_manager(serializer.validated_data["perimeter"])
        serializer.save(creator=self.request.user, status=WorkOrder.Status.OPEN)

    def perform_update(self, serializer):
        self._require_manager(serializer.instance.perimeter)
        if serializer.instance.status == WorkOrder.Status.VERIFIED:
            raise ValidationError("A VERIFIED Work Order cannot be edited.")
        serializer.save()

    def perform_destroy(self, instance):
        self._require_manager(instance.perimeter)
        if instance.status != WorkOrder.Status.OPEN:
            raise ValidationError("Only an OPEN Work Order can be removed.")
        instance.remove()

    def _require_manager(self, perimeter):
        if not can_manage_perimeter(self.request.user, perimeter):
            raise PermissionDenied("You are not a Manager of this Perimeter or its ancestors.")
