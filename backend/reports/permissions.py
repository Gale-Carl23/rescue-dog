from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import DogReport


class IsVerifiedEmail(BasePermission):
    message = "Verify your email address before doing this."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and (user.email_verified or user.is_staff))


class IsVerifiedRescuer(BasePermission):
    message = "Only verified rescuers can do this. Apply to become a rescuer first."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_verified_rescuer)


class ReportObjectPermission(BasePermission):
    """Read for everyone; edit/delete for the reporter while the report is open, or for moderators."""

    message = "Only the reporter can change this report, and only while it is still open."

    def has_object_permission(self, request, view, obj: DogReport):
        if request.method in SAFE_METHODS:
            return True
        user = request.user
        if user.can_moderate:
            return True
        return obj.reporter_id == user.id and obj.status == DogReport.Status.OPEN
