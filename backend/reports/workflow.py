"""Report status rules: which status can follow which, and who may make each move."""

from .models import DogReport

S = DogReport.Status

# status -> statuses it may move to through the /status/ endpoint
# (claiming and unclaiming have their own endpoints)
TRANSITIONS: dict[str, set[str]] = {
    S.OPEN: {S.DUPLICATE, S.CLOSED},
    S.CLAIMED: {S.EN_ROUTE, S.RESCUED, S.NOT_FOUND},
    S.EN_ROUTE: {S.RESCUED, S.NOT_FOUND},
    S.RESCUED: {S.CLOSED},
    S.NOT_FOUND: {S.OPEN, S.CLOSED},
    S.DUPLICATE: {S.OPEN},
    S.CLOSED: {S.OPEN},
}

# Moves the original reporter may make on their own report.
REPORTER_MOVES: set[tuple[str, str]] = {
    (S.OPEN, S.CLOSED),
    (S.OPEN, S.DUPLICATE),
}

ACTIVE_STATUSES = {S.CLAIMED, S.EN_ROUTE}


def can_change_status(user, report: DogReport, new_status: str) -> tuple[bool, str]:
    """Return (allowed, reason_if_not)."""
    if new_status not in TRANSITIONS.get(report.status, set()):
        return False, f"A report that is '{report.status}' can't move to '{new_status}'."
    if user.can_moderate:
        return True, ""
    if report.claimed_by_id == user.id and user.is_verified_rescuer:
        # The rescuer handling it may move it along, and may reopen/close after not_found or rescued.
        if report.status in ACTIVE_STATUSES or report.status in {S.NOT_FOUND, S.RESCUED}:
            return True, ""
    if report.reporter_id == user.id and (report.status, new_status) in REPORTER_MOVES:
        return True, ""
    return False, "You don't have permission to make this change."
