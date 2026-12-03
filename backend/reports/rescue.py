"""Rescue verification, shared by the API (views.py) and the Django admin (admin.py).

1. The rescuer handling the report sends a proof photo (+ optional note): status -> rescue_pending.
2. An admin checks the photo:
   - confirm: status -> rescued, the report leaves the map;
   - reject (with a reason): status -> claimed, the rescuer keeps it and can send new proof.
Every step is written to the report's timeline.
"""

from django.db import transaction
from django.utils import timezone

from .models import DogReport, ReportUpdate

S = DogReport.Status


class RescueError(Exception):
    """The report isn't in a state where this step is possible."""


def report_rescue(report_id, user, photo, note: str = "") -> ReportUpdate:
    """`photo` is the (main, thumb) pair from images.process_photo (already validated)."""
    main, _thumb = photo
    with transaction.atomic():
        report = DogReport.objects.select_for_update().get(pk=report_id)
        if report.status not in (S.CLAIMED, S.EN_ROUTE):
            raise RescueError("Only a report you're working on (claimed or on the way) can be reported as rescued.")
        if report.claimed_by_id != user.id:
            raise RescueError("Only the rescuer handling this report can report the rescue.")
        previous = report.status
        report.status = S.RESCUE_PENDING
        report.rescue_reported_at = timezone.now()
        report.save(update_fields=["status", "rescue_reported_at", "updated_at"])
        update = ReportUpdate(
            report=report,
            author=user,
            status_from=previous,
            status_to=S.RESCUE_PENDING,
            note=note.strip() or "Rescuer reports the dog is rescued. Waiting for an admin to check the photo.",
        )
        update.photo.save(main.name, main, save=False)
        update.save()
    return update


def confirm_rescue(report_id, admin, note: str = "") -> DogReport:
    with transaction.atomic():
        report = DogReport.objects.select_for_update().get(pk=report_id)
        if report.status != S.RESCUE_PENDING:
            raise RescueError("This report has no rescue waiting to be checked.")
        now = timezone.now()
        report.status = S.RESCUED
        report.rescued_at = now
        report.rescue_verified_by = admin
        report.save(update_fields=["status", "rescued_at", "rescue_verified_by", "updated_at"])
        ReportUpdate.objects.create(
            report=report,
            author=admin,
            status_from=S.RESCUE_PENDING,
            status_to=S.RESCUED,
            note=note.strip() or "Admin checked the photo and confirmed the rescue.",
        )
    return report


def reject_rescue(report_id, admin, reason: str) -> DogReport:
    reason = reason.strip()
    if not reason:
        raise RescueError("Say why the proof isn't enough, so the rescuer knows what to send.")
    with transaction.atomic():
        report = DogReport.objects.select_for_update().get(pk=report_id)
        if report.status != S.RESCUE_PENDING:
            raise RescueError("This report has no rescue waiting to be checked.")
        report.status = S.CLAIMED
        report.rescue_reported_at = None
        report.save(update_fields=["status", "rescue_reported_at", "updated_at"])
        ReportUpdate.objects.create(
            report=report,
            author=admin,
            status_from=S.RESCUE_PENDING,
            status_to=S.CLAIMED,
            note=f"Rescue proof not accepted: {reason}",
        )
    return report


def latest_proof(report: DogReport) -> ReportUpdate | None:
    """The most recent rescue proof (works with a prefetched `updates`)."""
    proofs = [u for u in report.updates.all() if u.status_to == S.RESCUE_PENDING and u.photo]
    return max(proofs, key=lambda u: u.created_at) if proofs else None
