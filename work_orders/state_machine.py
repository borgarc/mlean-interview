"""The Work Order lifecycle: which Transitions exist.

OPEN → IN_PROGRESS → COMPLETED → VERIFIED. No status can be skipped.
"""

from work_orders.models import Status

ALLOWED_TRANSITIONS = {
    (Status.OPEN, Status.IN_PROGRESS),
    (Status.IN_PROGRESS, Status.COMPLETED),
}


def is_allowed(from_status: str, to_status: str) -> bool:
    return (from_status, to_status) in ALLOWED_TRANSITIONS
