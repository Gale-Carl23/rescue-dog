from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils import timezone

from .models import RescuerApplication, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["-date_joined"]
    list_display = ["email", "first_name", "last_name", "role", "email_verified", "is_staff", "is_active"]
    list_filter = ["role", "email_verified", "is_staff", "is_active"]
    search_fields = ["email", "first_name", "last_name", "organization"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("first_name", "last_name", "phone", "organization")}),
        ("Rescuer", {"fields": ("role", "base_latitude", "base_longitude", "service_radius_km")}),
        (
            "Status",
            {"fields": ("email_verified", "is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),)


@admin.register(RescuerApplication)
class RescuerApplicationAdmin(admin.ModelAdmin):
    list_display = ["user", "organization", "status", "created_at", "reviewed_by"]
    list_filter = ["status"]
    search_fields = ["user__email", "organization"]
    readonly_fields = ["user", "created_at", "reviewed_by", "reviewed_at"]
    actions = ["approve", "reject"]

    @admin.action(description="Approve selected applications (make them rescuers)")
    def approve(self, request, queryset):
        count = 0
        for application in queryset.filter(status=RescuerApplication.Status.PENDING).select_related("user"):
            user = application.user
            user.role = User.Role.RESCUER
            if application.organization and not user.organization:
                user.organization = application.organization
            user.save(update_fields=["role", "organization"])
            application.status = RescuerApplication.Status.APPROVED
            application.reviewed_by = request.user
            application.reviewed_at = timezone.now()
            application.save(update_fields=["status", "reviewed_by", "reviewed_at"])
            count += 1
        self.message_user(request, f"Approved {count} application(s).", messages.SUCCESS)

    @admin.action(description="Reject selected applications")
    def reject(self, request, queryset):
        count = queryset.filter(status=RescuerApplication.Status.PENDING).update(
            status=RescuerApplication.Status.REJECTED, reviewed_by=request.user, reviewed_at=timezone.now()
        )
        self.message_user(request, f"Rejected {count} application(s).", messages.WARNING)
