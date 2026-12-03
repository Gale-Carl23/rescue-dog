from django.conf import settings
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from accounts.serializers import ContactUserSerializer, PublicUserSerializer

from .geo import snap
from .models import DogReport, Flag, ReportPhoto, ReportUpdate
from .rescue import latest_proof
from .workflow import ACTIVE_STATUSES, can_report_rescue, can_review_rescue


# ---------------------------------------------------------------------------
# Visibility rules
# ---------------------------------------------------------------------------
def can_see_exact_location(user, report: DogReport) -> bool:
    if not user or not user.is_authenticated:
        return False
    return user.can_moderate or user.is_verified_rescuer or report.reporter_id == user.id


def can_see_reporter_contact(user, report: DogReport) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.can_moderate:
        return True
    return report.claimed_by_id == user.id and user.is_verified_rescuer


# ---------------------------------------------------------------------------
# Read serializers
# ---------------------------------------------------------------------------
class ReportPhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportPhoto
        fields = ["id", "image", "thumbnail", "created_at"]


class ReportUpdateSerializer(serializers.ModelSerializer):
    author = PublicUserSerializer(read_only=True)

    class Meta:
        model = ReportUpdate
        fields = ["id", "author", "note", "status_from", "status_to", "photo", "created_at"]
        read_only_fields = ["id", "author", "status_from", "status_to", "photo", "created_at"]


class RescueProofSerializer(serializers.ModelSerializer):
    """The photo and note a rescuer sent as proof of the rescue."""

    author = PublicUserSerializer(read_only=True)

    class Meta:
        model = ReportUpdate
        fields = ["id", "author", "note", "photo", "created_at"]
        read_only_fields = fields


class _ReportReadMixin:
    """Applies location blurring and adds per-user permission hints."""

    def _user(self):
        request = self.context.get("request")
        return getattr(request, "user", None)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        user = self._user()
        exact = can_see_exact_location(user, instance)
        data["location_is_approximate"] = not exact
        if not exact:
            grid = settings.PUBLIC_LOCATION_GRID
            data["latitude"] = str(snap(instance.latitude, grid))
            data["longitude"] = str(snap(instance.longitude, grid))
            data["address_text"] = ""
            data["landmark"] = ""
            data["location_accuracy_m"] = None
        distance = getattr(instance, "distance_km", None)
        data["distance_km"] = round(distance, 2) if distance is not None else None
        return data


class DogReportListSerializer(_ReportReadMixin, serializers.ModelSerializer):
    thumbnail = serializers.SerializerMethodField()

    class Meta:
        model = DogReport
        fields = [
            "id",
            "condition",
            "urgency",
            "status",
            "dog_size",
            "description",
            "latitude",
            "longitude",
            "address_text",
            "landmark",
            "location_accuracy_m",
            "thumbnail",
            "created_at",
            "updated_at",
        ]

    def get_thumbnail(self, obj) -> str | None:
        photo = next(iter(obj.photos.all()), None)  # uses prefetch
        if not photo:
            return None
        request = self.context.get("request")
        url = photo.thumbnail.url
        return request.build_absolute_uri(url) if request else url


class DogReportDetailSerializer(_ReportReadMixin, serializers.ModelSerializer):
    reporter = PublicUserSerializer(read_only=True)
    claimed_by = PublicUserSerializer(read_only=True)
    photos = ReportPhotoSerializer(many=True, read_only=True)
    updates = ReportUpdateSerializer(many=True, read_only=True)
    rescue_proof = serializers.SerializerMethodField()

    class Meta:
        model = DogReport
        fields = [
            "id",
            "description",
            "condition",
            "urgency",
            "dog_size",
            "color_markings",
            "latitude",
            "longitude",
            "location_accuracy_m",
            "address_text",
            "landmark",
            "status",
            "reporter",
            "claimed_by",
            "claimed_at",
            "rescued_at",
            "rescue_reported_at",
            "rescue_proof",
            "photos",
            "updates",
            "is_hidden",
            "created_at",
            "updated_at",
        ]

    @extend_schema_field(RescueProofSerializer(allow_null=True))
    def get_rescue_proof(self, obj):
        if obj.status not in (DogReport.Status.RESCUE_PENDING, DogReport.Status.RESCUED, DogReport.Status.CLOSED):
            return None
        proof = latest_proof(obj)
        return RescueProofSerializer(proof, context=self.context).data if proof else None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        user = self._user()
        data["reporter_contact"] = (
            ContactUserSerializer(instance.reporter).data if can_see_reporter_contact(user, instance) else None
        )
        authed = bool(user and user.is_authenticated)
        is_owner = authed and instance.reporter_id == user.id
        is_handler = authed and instance.claimed_by_id == user.id
        data["permissions"] = {
            "is_owner": is_owner,
            "is_handler": is_handler,
            "can_edit": authed and (user.can_moderate or (is_owner and instance.status == DogReport.Status.OPEN)),
            "can_claim": authed and user.is_verified_rescuer and instance.status == DogReport.Status.OPEN,
            "can_unclaim": authed and instance.status in ACTIVE_STATUSES and (is_handler or user.can_moderate),
            "can_post_update": authed and (is_owner or is_handler or user.can_moderate),
            "can_flag": authed and not is_owner,
            "can_report_rescue": can_report_rescue(user, instance),
            "can_review_rescue": can_review_rescue(user, instance),
        }
        return data


# ---------------------------------------------------------------------------
# Write serializers
# ---------------------------------------------------------------------------
class DogReportWriteSerializer(serializers.ModelSerializer):
    photos = serializers.ListField(
        child=serializers.FileField(allow_empty_file=False),
        write_only=True,
        required=False,
        max_length=settings.MAX_PHOTOS_PER_REPORT,
    )

    class Meta:
        model = DogReport
        fields = [
            "description",
            "condition",
            "urgency",
            "dog_size",
            "color_markings",
            "latitude",
            "longitude",
            "location_accuracy_m",
            "address_text",
            "landmark",
            "photos",
        ]

    def validate_description(self, value):
        value = value.strip()
        if len(value) < 10:
            raise serializers.ValidationError("Please describe the dog and the situation (at least 10 characters).")
        return value

    def validate(self, attrs):
        if self.instance is None and not attrs.get("photos"):
            raise serializers.ValidationError({"photos": "Add at least one photo of the dog."})
        if self.instance is not None and "photos" in attrs:
            raise serializers.ValidationError({"photos": "Add photos through the /photos/ endpoint."})
        return attrs


class StatusChangeSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=DogReport.Status.choices)
    note = serializers.CharField(max_length=2000, required=False, allow_blank=True)


class ReportRescueSerializer(serializers.Serializer):
    photo = serializers.FileField(allow_empty_file=False, help_text="Photo of the dog, safe, as proof of the rescue.")
    note = serializers.CharField(max_length=2000, required=False, allow_blank=True)


class ConfirmRescueSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=2000, required=False, allow_blank=True)


class RejectRescueSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=2000, help_text="Why the proof isn't enough. Shown to the rescuer.")


class UpdateCreateSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    photo = serializers.FileField(required=False, allow_empty_file=False)

    def validate(self, attrs):
        if not attrs.get("note", "").strip() and not attrs.get("photo"):
            raise serializers.ValidationError("Add a note, a photo, or both.")
        return attrs


class PhotoUploadSerializer(serializers.Serializer):
    photos = serializers.ListField(
        child=serializers.FileField(allow_empty_file=False),
        min_length=1,
        max_length=settings.MAX_PHOTOS_PER_REPORT,
    )


class FlagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Flag
        fields = ["reason", "details"]
