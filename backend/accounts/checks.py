"""Extra `manage.py check --deploy` checks for this project's own production settings."""

from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security, deploy=True)
def production_settings(app_configs, **kwargs):
    issues = []
    if settings.DEBUG:
        return issues
    if settings.ADMIN_URL.strip("/") == "admin":
        issues.append(
            Warning(
                "The Django admin is at the default /admin/ path.",
                hint="Set ADMIN_URL to something hard to guess, e.g. ADMIN_URL=manage-8f3k2/",
                id="rescuedog.W001",
            )
        )
    if settings.DATABASES["default"]["ENGINE"].endswith("sqlite3"):
        issues.append(
            Warning(
                "Production is using SQLite.",
                hint="Set DATABASE_URL to a PostgreSQL database.",
                id="rescuedog.W002",
            )
        )
    if getattr(settings, "CORS_ALLOW_ALL_ORIGINS", False) or "*" in settings.CORS_ALLOWED_ORIGINS:
        issues.append(
            Warning(
                "CORS allows every origin while credentials (the refresh cookie) are allowed.",
                hint="List only your frontend's origin in CORS_ALLOWED_ORIGINS.",
                id="rescuedog.W003",
            )
        )
    if settings.FRONTEND_URL.startswith("http://") and "localhost" not in settings.FRONTEND_URL:
        issues.append(
            Warning(
                "FRONTEND_URL is not HTTPS, so emailed verification and reset links would be sent over plain HTTP.",
                hint="Use the https:// address of the frontend.",
                id="rescuedog.W004",
            )
        )
    return issues
