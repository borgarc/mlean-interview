from django.db import transaction
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from access.permissions import can_create_work_orders, can_manage_perimeter
from work_orders.filters import WorkOrderFilter
from work_orders.models import WorkOrder
from work_orders.pagination import WorkOrderCursorPagination
from work_orders.permissions import visible_work_orders
from work_orders.serializers import (
    TransitionSerializer,
    WorkOrderExpandedSerializer,
    WorkOrderListSerializer,
    WorkOrderSerializer,
    WorkOrderTableSerializer,
)
from work_orders.state_machine import ALLOWED_TRANSITIONS

# ?view= → the read-only serializer that draws it (list, the default, has no joins).
SERIALIZER_BY_VIEW = {
    "list": WorkOrderListSerializer,
    "table": WorkOrderTableSerializer,
    "expanded": WorkOrderExpandedSerializer,
}
# Actions that draw Work Orders with ?view; writes keep WorkOrderSerializer.
READ_ACTIONS = ("list", "retrieve")
# Actions that only a Manager of the Work Order's Perimeter (or the Administrator) may run.
EDIT_ACTIONS = ("update", "partial_update", "destroy")
# Actions that check the Work Order's status and then write it: they lock its row
# so a concurrent write can't change the status between the check and the write.
# Each one runs in @transaction.atomic; without it Django refuses the locking query
# (TransactionManagementError). Most tests run inside a transaction and wouldn't
# notice a missing one: the transaction=True tests in test_concurrency.py do.
LOCKING_ACTIONS = (*EDIT_ACTIONS, "transitions")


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
        if self.action == "transitions":
            return TransitionSerializer
        return WorkOrderSerializer

    def get_queryset(self):
        queryset = visible_work_orders(self.request.user)
        if self.action in READ_ACTIONS:
            relations = self.get_serializer_class().select_related
            # Guarded: an empty select_related() means "follow every non-null FK".
            if relations:
                queryset = queryset.select_related(*relations)
        if self.action in LOCKING_ACTIONS:
            # NO KEY: only non-key columns change, so rows that reference this
            # Work Order (e.g. new Transitions) aren't blocked.
            queryset = queryset.select_for_update(no_key=True)
        return queryset

    def filter_queryset(self, queryset):
        # The filters belong to the list. DRF also runs them in get_object(), where
        # ?status=VERIFIED would turn an OPEN Work Order's detail into a 404.
        if self.action != "list":
            return queryset
        return super().filter_queryset(queryset)

    def check_permissions(self, request):
        # Runs before the body is validated: someone who manages no Perimeter can't
        # create anywhere, so they get 403 whatever they send. Where a Manager may
        # create depends on the body's Perimeter, checked again in perform_create.
        super().check_permissions(request)
        if self.action == "create" and not can_create_work_orders(request.user):
            raise PermissionDenied("You are not a Manager of any Perimeter.")

    def check_object_permissions(self, request, obj):
        # Runs inside get_object(): after the visibility filter (out of scope → 404)
        # and before the body is validated, so a non-Manager always gets 403.
        super().check_object_permissions(request, obj)
        if self.action in EDIT_ACTIONS:
            self._require_manager(obj.perimeter)

    def perform_create(self, serializer):
        self._require_manager(serializer.validated_data["perimeter"])
        serializer.save(creator=self.request.user, status=WorkOrder.Status.OPEN)

    def perform_update(self, serializer):
        if serializer.instance.status == WorkOrder.Status.VERIFIED:
            raise ValidationError("A VERIFIED Work Order cannot be edited.")
        serializer.save()

    @transaction.atomic
    def update(self, request, *args, **kwargs):  # PATCH goes through here too
        return super().update(request, *args, **kwargs)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        return super().destroy(request, *args, **kwargs)

    def perform_destroy(self, instance):
        if instance.status != WorkOrder.Status.OPEN:
            raise ValidationError("Only an OPEN Work Order can be removed.")
        instance.remove()

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def transitions(self, request, pk=None):
        """POST /work-orders/{id}/transitions/: creating a Transition is what
        changes the Work Order's status.

        Checked in the order of the spec: the Transition exists (400), then the
        actor (403), then its requirements (400). Unlike an edit, the actor is
        checked after the body, because who may act depends on the Transition."""
        work_order = self.get_object()  # locked: the status can't change under us
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        to_status = serializer.validated_data["to_status"]
        rule = ALLOWED_TRANSITIONS.get((work_order.status, to_status))
        if rule is None:
            raise ValidationError(
                {"to_status": [f"A Work Order cannot go from {work_order.status} to {to_status}."]}
            )
        if not rule.actor(request.user, work_order):
            raise PermissionDenied(
                f"You cannot move this Work Order from {work_order.status} to {to_status}."
            )
        if rule.requires_assignee and work_order.assignee_id is None:
            raise ValidationError({"assignee": ["This Transition needs an Assignee."]})
        serializer.save(work_order=work_order, from_status=work_order.status, user=request.user)
        work_order.status = to_status
        work_order.save(update_fields=["status", "updated_at"])
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def _requested_view(self):
        # A bare `?view=` counts as no view at all.
        view = self.request.query_params.get("view") or "list"
        if view not in SERIALIZER_BY_VIEW:
            raise ValidationError({"view": [f"Use one of: {', '.join(SERIALIZER_BY_VIEW)}."]})
        return view

    def _require_manager(self, perimeter):
        if not can_manage_perimeter(self.request.user, perimeter):
            raise PermissionDenied("You are not a Manager of this Perimeter or its ancestors.")
