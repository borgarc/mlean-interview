from rest_framework import serializers

from access.models import User
from organization.models import Perimeter
from work_orders.models import WorkOrder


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
