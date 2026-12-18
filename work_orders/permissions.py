"""Who can see and act on Work Orders. Builds on access.permissions, which knows
the Perimeter tree and the roles but nothing about Work Orders."""

from django.db.models import Q, QuerySet

from access.models import PerimeterRole, User
from access.permissions import can_manage_perimeter, perimeters_with_role
from organization.models import PerimeterClosure
from work_orders.models import WorkOrder


def visible_work_orders(user: User) -> QuerySet[WorkOrder]:
    """Work Orders the user can read (ADR 0002): the whole Facility for its
    Administrator; otherwise those in a Perimeter where the user has a role or
    in its descendants, plus those the user is the Assignee of."""
    facility_work_orders = WorkOrder.objects.in_facility_of(user)
    if user.is_facility_admin:
        return facility_work_orders
    # Subquery rather than a join, so a user with roles on several ancestors
    # of the same Perimeter doesn't get duplicated rows.
    visible_perimeters = PerimeterClosure.descendant_ids(perimeters_with_role(user))
    return facility_work_orders.filter(Q(perimeter_id__in=visible_perimeters) | Q(assignee=user))


def can_create_work_orders(user: User) -> bool:
    """True if the user could create a Work Order somewhere: the Facility's
    Administrator or a Manager of at least one of its Perimeters. Needs no body,
    so it can be checked before validating one; can_manage_perimeter decides where."""
    return user.is_facility_admin or perimeters_with_role(user, PerimeterRole.Role.MANAGER).exists()


def can_transition_work_order(user: User, work_order: WorkOrder) -> bool:
    """True if the user can make a Transition of the Work Order: its Assignee, a
    Manager of its Perimeter or of an ancestor, or the Administrator."""
    return work_order.assignee_id == user.pk or can_manage_perimeter(user, work_order.perimeter)
