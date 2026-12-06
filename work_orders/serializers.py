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
        fields["perimeter"].queryset = Perimeter.objects.filter(facility_id=facility_id)
        fields["assignee"].queryset = User.objects.filter(facility_id=facility_id)
        return fields
