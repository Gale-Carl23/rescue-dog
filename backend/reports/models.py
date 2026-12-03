import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


def _random_name(prefix: str, filename: str) -> str:
    # Never reuse the uploaded file name: random name, extension set by our re-encoder.
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    return f"{prefix}/{uuid.uuid4().hex}.{ext}"


def report_photo_path(instance, filename):
    return _random_name("reports", filename)


def report_thumb_path(instance, filename):
    return _random_name("reports/thumbs", filename)


def update_photo_path(instance, filename):
    return _random_name("updates", filename)


class DogReport(models.Model):
    class Condition(models.TextChoices):
        INJURED = "injured", "Injured"
        SICK = "sick", "Sick"
        TRAPPED = "trapped", "Trapped"
        ABANDONED = "abandoned", "Abandoned"
        STRAY = "stray", "Stray"
        PUPPY_LITTER = "puppy_litter", "Puppy / litter"
        AGGRESSIVE = "aggressive", "Aggressive / scared"
        OTHER = "other", "Other"

    class Urgency(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    class Size(models.TextChoices):
        SMALL = "small", "Small"
        MEDIUM = "medium", "Medium"
        LARGE = "large", "Large"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLAIMED = "claimed", "Claimed"
        EN_ROUTE = "en_route", "Rescuer on the way"
        RESCUE_PENDING = "rescue_pending", "Rescue reported, awaiting check"
        RESCUED = "rescued", "Rescued"
        NOT_FOUND = "not_found", "Not found"
        DUPLICATE = "duplicate", "Duplicate"
        CLOSED = "closed", "Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reports")

    description = models.TextField(max_length=2000)
    condition = models.CharField(max_length=20, choices=Condition.choices)
    urgency = models.CharField(max_length=10, choices=Urgency.choices, default=Urgency.MEDIUM)
    dog_size = models.CharField(max_length=10, choices=Size.choices, blank=True)
    color_markings = models.CharField(max_length=200, blank=True)

    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, validators=[MinValueValidator(-90), MaxValueValidator(90)]
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, validators=[MinValueValidator(-180), MaxValueValidator(180)]
    )
    location_accuracy_m = models.PositiveIntegerField(null=True, blank=True)
    address_text = models.CharField(max_length=300, blank=True)
    landmark = models.CharField(max_length=300, blank=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True)
    claimed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="claimed_reports"
    )
    claimed_at = models.DateTimeField(null=True, blank=True)
    rescued_at = models.DateTimeField(null=True, blank=True, help_text="When an admin confirmed the rescue.")
    rescue_reported_at = models.DateTimeField(null=True, blank=True)
    rescue_verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    is_hidden = models.BooleanField(default=False, help_text="Hidden by moderation or by flags.")
    is_deleted = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "urgency"]),
            models.Index(fields=["latitude", "longitude"]),
        ]

    def __str__(self):
        return f"{self.get_condition_display()} dog ({self.get_status_display()}) — {self.created_at:%Y-%m-%d}"


class ReportPhoto(models.Model):
    report = models.ForeignKey(DogReport, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to=report_photo_path)
    thumbnail = models.ImageField(upload_to=report_thumb_path)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Photo {self.pk} of report {self.report_id}"


class ReportUpdate(models.Model):
    """Timeline entry: a note, a status change, or both. Also serves as the audit trail."""

    report = models.ForeignKey(DogReport, on_delete=models.CASCADE, related_name="updates")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    note = models.TextField(max_length=2000, blank=True)
    status_from = models.CharField(max_length=20, choices=DogReport.Status.choices, blank=True)
    status_to = models.CharField(max_length=20, choices=DogReport.Status.choices, blank=True)
    photo = models.ImageField(upload_to=update_photo_path, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        change = f"{self.status_from or '-'} -> {self.status_to}" if self.status_to else "note"
        return f"{change} on report {self.report_id}"


class Flag(models.Model):
    class Reason(models.TextChoices):
        SPAM = "spam", "Spam"
        FAKE = "fake", "Fake / not a real dog in need"
        DUPLICATE = "duplicate", "Duplicate"
        INAPPROPRIATE = "inappropriate", "Inappropriate content"
        OTHER = "other", "Other"

    report = models.ForeignKey(DogReport, on_delete=models.CASCADE, related_name="flags")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    reason = models.CharField(max_length=16, choices=Reason.choices)
    details = models.CharField(max_length=500, blank=True)
    resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["report", "user"], name="one_flag_per_user_per_report")]

    def __str__(self):
        return f"{self.get_reason_display()} flag on report {self.report_id}"
