from django.contrib import admin
from django.utils.html import format_html

from .models import DogReport, Flag, ReportPhoto, ReportUpdate


class ReportPhotoInline(admin.TabularInline):
    model = ReportPhoto
    extra = 0
    fields = ["preview", "uploaded_by", "created_at"]
    readonly_fields = ["preview", "uploaded_by", "created_at"]

    @admin.display(description="Photo")
    def preview(self, obj):
        return format_html('<img src="{}" style="height:80px;border-radius:4px">', obj.thumbnail.url) if obj.pk else ""


class ReportUpdateInline(admin.TabularInline):
    model = ReportUpdate
    extra = 0
    fields = ["created_at", "author", "status_from", "status_to", "note"]
    readonly_fields = fields
    can_delete = False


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
    readonly_fields = ["id", "reporter", "created_at", "updated_at", "claimed_at", "rescued_at", "map_link"]
    inlines = [ReportPhotoInline, ReportUpdateInline, FlagInline]
    actions = ["hide", "unhide"]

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
