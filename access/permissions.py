"""Access rules over the Perimeter tree.

Roles only flow down the tree: a role on a Perimeter covers it and all of its
descendants, never its ancestors. The closure table answers "is X an ancestor
of Y?" with one indexed join (ADR 0001).
"""

from django.db.models import Q, QuerySet

from access.models import PerimeterRole, User
from organization.models import Perimeter, PerimeterClosure
from work_orders.models import WorkOrder


def visible_work_orders(user: User) -> QuerySet[WorkOrder]:
    """Work Orders the user can read (ADR 0002): the whole Facility for its
    Administrator; otherwise those in a Perimeter where the user has a role or
    in its descendants, plus those the user is the Assignee of."""
    facility_work_orders = WorkOrder.objects.filter(facility_id=user.facility_id)
    if user.is_facility_admin:
        return facility_work_orders
    # Subquery rather than a join, so a user with roles on several ancestors
    # of the same Perimeter doesn't get duplicated rows. all_objects: a role on a
    # removed Perimeter still counts, as before (pending decision).
    visible_perimeters = PerimeterClosure.descendant_ids(
        Perimeter.all_objects.filter(roles__user=user)
    )
    return facility_work_orders.filter(Q(perimeter_id__in=visible_perimeters) | Q(assignee=user))


def can_manage_perimeter(user: User, perimeter: Perimeter) -> bool:
    """True if the user is the Facility's Administrator or a Manager of the
    Perimeter or of one of its ancestors."""
    if user.facility_id != perimeter.facility_id:
        return False
    if user.is_facility_admin:
        return True
    return PerimeterRole.objects.filter(
        user=user,
        role=PerimeterRole.Role.MANAGER,
        perimeter__descendant_links__descendant=perimeter,
    ).exists()


def can_create_work_orders(user: User) -> bool:
    """True if the user could create a Work Order somewhere: the Facility's
    Administrator or a Manager of at least one of its Perimeters. Needs no body,
    so it can be checked before validating one; can_manage_perimeter decides where."""
    return (
        user.is_facility_admin
        or PerimeterRole.objects.filter(
            user=user,
            role=PerimeterRole.Role.MANAGER,
            perimeter__facility_id=user.facility_id,
        ).exists()
    )


def can_move_work_order(user: User, work_order: WorkOrder) -> bool:
    """True if the user can move the Work Order along its lifecycle: its
    Assignee, a Manager of its Perimeter or of an ancestor, or the Administrator."""
    return work_order.assignee_id == user.pk or can_manage_perimeter(user, work_order.perimeter)
