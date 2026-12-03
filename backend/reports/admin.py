from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html

from . import rescue
from .models import DogReport, Flag, ReportPhoto, ReportUpdate

ADMIN_REJECT_REASON = "The photo doesn't clearly show the dog safe. Please send a clearer photo."


class ReportPhotoInline(admin.TabularInline):
    model = ReportPhoto
    extra = 0
    fields = ["preview", "uploaded_by", "created_at"]
    readonly_fields = ["preview", "uploaded_by", "created_at"]

    @admin.display(description="Photo")
    def preview(self, obj):
        return format_html('<img src="{}" height="80" alt="">', obj.thumbnail.url) if obj.pk else ""


class ReportUpdateInline(admin.TabularInline):
    model = ReportUpdate
    extra = 0
    fields = ["created_at", "author", "status_from", "status_to", "note", "photo_preview"]
    readonly_fields = fields
    can_delete = False

    @admin.display(description="Photo")
    def photo_preview(self, obj):
        if not obj.photo:
            return ""
        return format_html(
            '<a href="{0}" target="_blank" rel="noopener"><img src="{0}" height="80" alt=""></a>',
            obj.photo.url,
        )


class FlagInline(admin.TabularInline):
    model = Flag
    extra = 0
    fields = ["user", "reason", "details", "resolved", "created_at"]
    readonly_fields = ["user", "reason", "details", "created_at"]


@admin.register(DogReport)
class DogReportAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "condition",
        "urgency",
        "status",
        "reporter",
        "claimed_by",
        "flag_count",
        "is_hidden",
        "is_deleted",
        "created_at",
    ]
    list_filter = ["status", "urgency", "condition", "is_hidden", "is_deleted"]
    search_fields = ["description", "address_text", "landmark", "reporter__email", "claimed_by__email"]
    readonly_fields = [
        "id",
        "reporter",
        "created_at",
        "updated_at",
        "claimed_at",
        "rescue_proof",
        "rescue_reported_at",
        "rescued_at",
        "rescue_verified_by",
        "map_link",
    ]
    inlines = [ReportPhotoInline, ReportUpdateInline, FlagInline]
    actions = ["confirm_rescue", "reject_rescue", "hide", "unhide"]

    @admin.display(description="Rescue proof")
    def rescue_proof(self, obj):
        proof = rescue.latest_proof(obj) if obj.pk else None
        if not proof:
            return "-"
        return format_html(
            '<a href="{0}" target="_blank" rel="noopener"><img src="{0}" width="420" alt="Rescue proof"></a>'
            "<p>{1}</p><p>Sent by {2} on {3}</p>",
            proof.photo.url,
            proof.note,
            proof.author or "deleted user",
            # format_html escapes arguments to strings first, so format the date here.
            timezone.localtime(proof.created_at).strftime("%Y-%m-%d %H:%M"),
        )

    def _rescue_action(self, request, queryset, step, *args):
        done, skipped = 0, 0
        for report in queryset:
            try:
                step(report.pk, request.user, *args)
                done += 1
            except rescue.RescueError:
                skipped += 1
        if done:
            self.message_user(request, f"{done} report(s) updated.", messages.SUCCESS)
        if skipped:
            self.message_user(
                request, f"{skipped} report(s) skipped: no rescue waiting to be checked.", messages.WARNING
            )

    @admin.action(description="Confirm rescue (photo checked): mark rescued, remove from map")
    def confirm_rescue(self, request, queryset):
        self._rescue_action(request, queryset, rescue.confirm_rescue)

    @admin.action(description="Reject rescue proof: send back to the rescuer")
    def reject_rescue(self, request, queryset):
        self._rescue_action(request, queryset, rescue.reject_rescue, ADMIN_REJECT_REASON)

    @admin.display(description="Flags")
    def flag_count(self, obj):
        return obj.flags.filter(resolved=False).count()

    @admin.display(description="Map")
    def map_link(self, obj):
        return format_html(
            '<a href="https://www.openstreetmap.org/?mlat={0}&mlon={1}#map=18/{0}/{1}" target="_blank" rel="noopener">'
            "Open in OpenStreetMap</a>",
            obj.latitude,
            obj.longitude,
        )

    @admin.action(description="Hide selected reports")
    def hide(self, request, queryset):
        queryset.update(is_hidden=True)

    @admin.action(description="Unhide selected reports and resolve their flags")
    def unhide(self, request, queryset):
        queryset.update(is_hidden=False)
        Flag.objects.filter(report__in=queryset).update(resolved=True)


@admin.register(Flag)
class FlagAdmin(admin.ModelAdmin):
    list_display = ["report", "user", "reason", "resolved", "created_at"]
    list_filter = ["reason", "resolved"]
