from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError

from access.permissions import can_manage_perimeter, visible_work_orders
from work_orders.filters import WorkOrderFilter
from work_orders.models import WorkOrder
from work_orders.pagination import WorkOrderCursorPagination
from work_orders.serializers import (
    WorkOrderExpandedSerializer,
    WorkOrderListSerializer,
    WorkOrderSerializer,
    WorkOrderTableSerializer,
)

# ?view= → the read-only serializer that draws it (list, the default, has no joins).
SERIALIZER_BY_VIEW = {
    "list": WorkOrderListSerializer,
    "table": WorkOrderTableSerializer,
    "expanded": WorkOrderExpandedSerializer,
}
# Actions that draw Work Orders with ?view; writes keep WorkOrderSerializer.
READ_ACTIONS = ("list", "retrieve")


class WorkOrderViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = WorkOrderSerializer
    pagination_class = WorkOrderCursorPagination
    filter_backends = [DjangoFilterBackend]
    filterset_class = WorkOrderFilter

    def get_serializer_class(self):
        if self.action in READ_ACTIONS:
            return SERIALIZER_BY_VIEW[self._requested_view()]
        return WorkOrderSerializer

    def get_queryset(self):
        queryset = visible_work_orders(self.request.user)
        if self.action in READ_ACTIONS:
            relations = self.get_serializer_class().select_related
            # Guarded: an empty select_related() means "follow every non-null FK".
            if relations:
                queryset = queryset.select_related(*relations)
        return queryset

    def filter_queryset(self, queryset):
        # The filters belong to the list. DRF also runs them in get_object(), where
        # ?status=VERIFIED would turn an OPEN Work Order's detail into a 404.
        if self.action != "list":
            return queryset
        return super().filter_queryset(queryset)

    def check_object_permissions(self, request, obj):
        # Runs inside get_object(): after the visibility filter (out of scope → 404)
        # and before the body is validated, so a non-Manager always gets 403.
        super().check_object_permissions(request, obj)
        if self.action in ("update", "partial_update", "destroy"):
            self._require_manager(obj.perimeter)

    def perform_create(self, serializer):
        self._require_manager(serializer.validated_data["perimeter"])
        serializer.save(creator=self.request.user, status=WorkOrder.Status.OPEN)

    def perform_update(self, serializer):
        if serializer.instance.status == WorkOrder.Status.VERIFIED:
            raise ValidationError("A VERIFIED Work Order cannot be edited.")
        serializer.save()

    def perform_destroy(self, instance):
        if instance.status != WorkOrder.Status.OPEN:
            raise ValidationError("Only an OPEN Work Order can be removed.")
        instance.remove()

    def _requested_view(self):
        # A bare `?view=` counts as no view at all.
        view = self.request.query_params.get("view") or "list"
        if view not in SERIALIZER_BY_VIEW:
            raise ValidationError({"view": [f"Use one of: {', '.join(SERIALIZER_BY_VIEW)}."]})
        return view

    def _require_manager(self, perimeter):
        if not can_manage_perimeter(self.request.user, perimeter):
            raise PermissionDenied("You are not a Manager of this Perimeter or its ancestors.")
