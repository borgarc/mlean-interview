"""Access rules over the Perimeter tree.

Roles only flow down the tree: a role on a Perimeter covers it and all of its
descendants, never its ancestors. The closure table answers "is X an ancestor
of Y?" with one indexed join (ADR 0001).
"""

from access.models import PerimeterRole, User
from organization.models import Perimeter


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
