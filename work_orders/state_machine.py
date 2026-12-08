"""The Work Order lifecycle: which Transitions exist and the rules of each.

The full lifecycle is OPEN → IN_PROGRESS → COMPLETED → VERIFIED, with no status
skipped. Only the Transitions listed in ALLOWED_TRANSITIONS exist; anything
else (a skip, going back, leaving VERIFIED) is not a Transition at all.
"""

from collections.abc import Callable
from dataclasses import dataclass

from access.models import User
from access.permissions import can_move_work_order
from work_orders.models import WorkOrder

Status = WorkOrder.Status


@dataclass(frozen=True)
class TransitionRule:
    # Who may make the Transition.
    actor: Callable[[User, WorkOrder], bool]
    requires_assignee: bool = False


ALLOWED_TRANSITIONS: dict[tuple[Status, Status], TransitionRule] = {
    (Status.OPEN, Status.IN_PROGRESS): TransitionRule(can_move_work_order, requires_assignee=True),
    (Status.IN_PROGRESS, Status.COMPLETED): TransitionRule(can_move_work_order),
}


def transition_rule(from_status: Status, to_status: Status) -> TransitionRule | None:
    """The rule of the Transition from → to, or None if that Transition doesn't exist."""
    return ALLOWED_TRANSITIONS.get((from_status, to_status))
