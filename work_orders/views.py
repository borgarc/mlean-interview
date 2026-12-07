from django.utils import timezone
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
        perimeter = serializer.validated_data["perimeter"]
        if not can_manage_perimeter(self.request.user, perimeter):
            raise PermissionDenied("You are not a Manager of this Perimeter or its ancestors.")
        serializer.save(creator=self.request.user, status=WorkOrder.Status.OPEN)

    def perform_update(self, serializer):
        if not can_manage_perimeter(self.request.user, serializer.instance.perimeter):
            raise PermissionDenied("You are not a Manager of this Perimeter or its ancestors.")
        if serializer.instance.status == WorkOrder.Status.VERIFIED:
            raise ValidationError("A VERIFIED Work Order cannot be edited.")
        serializer.save()

    def perform_destroy(self, instance):
        if not can_manage_perimeter(self.request.user, instance.perimeter):
            raise PermissionDenied("You are not a Manager of this Perimeter or its ancestors.")
        if instance.status != WorkOrder.Status.OPEN:
            raise ValidationError("Only an OPEN Work Order can be removed.")
        # Soft delete: the row stays for history; the default manager hides it.
        instance.date_removed = timezone.now()
        instance.save(update_fields=["date_removed"])
