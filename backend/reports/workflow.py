"""Report status rules: which status can follow which, and who may make each move.

Rescues are verified: the rescuer reports the rescue with a proof photo (status `rescue_pending`),
then an admin checks the photo and confirms (`rescued`, which takes the report off the map) or
sends it back (`claimed`). Those moves have their own endpoints in views.py / rescue.py, so
`rescue_pending` never appears in TRANSITIONS below.
"""

from .models import DogReport

S = DogReport.Status

# status -> statuses it may move to through the /status/ endpoint
# (claim, unclaim, report-rescue, confirm-rescue and reject-rescue have their own endpoints)
TRANSITIONS: dict[str, set[str]] = {
    S.OPEN: {S.DUPLICATE, S.CLOSED},
    S.CLAIMED: {S.EN_ROUTE, S.RESCUED, S.NOT_FOUND},
    S.EN_ROUTE: {S.RESCUED, S.NOT_FOUND},
    S.RESCUED: {S.CLOSED},
    S.NOT_FOUND: {S.OPEN, S.CLOSED},
    S.DUPLICATE: {S.OPEN},
    S.CLOSED: {S.OPEN},
}

# Only admins may set these through /status/ (rescuers must send proof via report-rescue).
MODERATOR_ONLY_TARGETS: set[str] = {S.RESCUED}

# Moves the original reporter may make on their own report.
REPORTER_MOVES: set[tuple[str, str]] = {
    (S.OPEN, S.CLOSED),
    (S.OPEN, S.DUPLICATE),
}

# The rescuer is out working on it: counts toward the claim limit and can be released.
ACTIVE_STATUSES = {S.CLAIMED, S.EN_ROUTE}
# Still the rescuer's job, including while an admin checks the proof.
IN_PROGRESS_STATUSES = ACTIVE_STATUSES | {S.RESCUE_PENDING}
# Shown on the map. Rescued, closed, duplicate and not-found reports drop off it.
MAP_STATUSES = {S.OPEN, S.CLAIMED, S.EN_ROUTE, S.RESCUE_PENDING}


def can_change_status(user, report: DogReport, new_status: str) -> tuple[bool, str]:
    """Return (allowed, reason_if_not)."""
    if new_status not in TRANSITIONS.get(report.status, set()):
        return False, f"A report that is '{report.status}' can't move to '{new_status}'."
    if user.can_moderate:
        return True, ""
    if new_status in MODERATOR_ONLY_TARGETS:
        return False, "Report the rescue with a photo instead. An admin will check it and mark the dog rescued."
    if report.claimed_by_id == user.id and user.is_verified_rescuer:
        # The rescuer handling it may move it along, and may reopen/close after not_found or rescued.
        if report.status in ACTIVE_STATUSES or report.status in {S.NOT_FOUND, S.RESCUED}:
            return True, ""
    if report.reporter_id == user.id and (report.status, new_status) in REPORTER_MOVES:
        return True, ""
    return False, "You don't have permission to make this change."


def can_report_rescue(user, report: DogReport) -> bool:
    return bool(
        user
        and user.is_authenticated
        and user.is_verified_rescuer
        and report.claimed_by_id == user.id
        and report.status in ACTIVE_STATUSES
    )


def can_review_rescue(user, report: DogReport) -> bool:
    return bool(user and user.is_authenticated and user.can_moderate and report.status == S.RESCUE_PENDING)
