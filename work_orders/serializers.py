from rest_framework import serializers

from access.models import User
from organization.models import Perimeter
from work_orders.models import Transition, WorkOrder


class WorkOrderSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkOrder
        fields = [
            "id",
            "perimeter",
            "description",
            "priority",
            "status",
            "assignee",
            "creator",
            "due_date",
            "created_at",
        ]
        # Status and Creator are always set by the server, whatever the body says.
        read_only_fields = ["status", "creator", "created_at"]

    def get_fields(self):
        # Perimeter and Assignee can only be picked from the user's own Facility.
        fields = super().get_fields()
        facility_id = self.context["request"].user.facility_id
        if self.instance is None:
            fields["perimeter"].queryset = Perimeter.objects.filter(facility_id=facility_id)
        else:
            # A Work Order never changes Perimeter: editing it would mean checking
            # permissions on two Perimeters. Move = remove and create another.
            fields["perimeter"] = serializers.PrimaryKeyRelatedField(read_only=True)
        fields["assignee"].queryset = User.objects.filter(facility_id=facility_id)
        return fields

    def validate_assignee(self, assignee):
        # Started work always has someone responsible (OPEN → IN_PROGRESS requires
        # an Assignee); an edit must not undo that.
        if assignee is None and self.instance and self.instance.status != WorkOrder.Status.OPEN:
            raise serializers.ValidationError("A started Work Order must keep its Assignee.")
        return assignee

    def update(self, instance, validated_data):
        # Write only the edited columns: a full save would also write the
        # `status` read when the request started, undoing a concurrent Transition.
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=[*validated_data, "updated_at"])
        return instance


class WorkOrderListSerializer(serializers.ModelSerializer):
    """?view=list, the default. Read-only views extend each other (list → table →
    expanded); each declares the relations it shows, and the queryset loads only
    those, so a page costs the same queries whatever its size."""

    select_related: tuple[str, ...] = ()

    class Meta:
        model = WorkOrder
        fields = ["id", "description", "status", "priority"]


class WorkOrderTableSerializer(WorkOrderListSerializer):
    """?view=table: adds the due date and the names, for a row of a table."""

    select_related = ("perimeter", "creator", "assignee")
    perimeter_name = serializers.CharField(source="perimeter.name")
    creator_name = serializers.CharField(source="creator.display_name")
    # No Assignee → null (DRF stops at a None in the dotted source).
    assignee_name = serializers.CharField(source="assignee.display_name", allow_null=True)

    class Meta(WorkOrderListSerializer.Meta):
        fields = [
            *WorkOrderListSerializer.Meta.fields,
            "due_date",
            "perimeter_name",
            "creator_name",
            "assignee_name",
        ]


class PerimeterSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Perimeter
        fields = ["id", "name", "parent"]


class UserSummarySerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="get_full_name")

    class Meta:
        model = User
        fields = ["id", "username", "full_name", "email"]


class WorkOrderExpandedSerializer(WorkOrderTableSerializer):
    """?view=expanded: nests the Perimeter, Creator and Assignee, for a detail card.
    Same relations as the table view, so it reuses its select_related."""

    perimeter = PerimeterSummarySerializer()
    creator = UserSummarySerializer()
    assignee = UserSummarySerializer(allow_null=True)

    class Meta(WorkOrderTableSerializer.Meta):
        fields = [*WorkOrderTableSerializer.Meta.fields, "perimeter", "creator", "assignee"]


class TransitionSerializer(serializers.ModelSerializer):
    """A Transition: the body only chooses where to go and why; the origin,
    the user and the date are set by the server."""

    class Meta:
        model = Transition
        fields = ["id", "from_status", "to_status", "user", "comment", "created_at"]
        read_only_fields = ["from_status", "user", "created_at"]
