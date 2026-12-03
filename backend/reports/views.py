from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Prefetch, Q
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from . import rescue
from .geo import bounding_box, haversine_km
from .images import process_photo
from .models import DogReport, ReportPhoto, ReportUpdate
from .permissions import IsVerifiedEmail, IsVerifiedRescuer, ReportObjectPermission
from .serializers import (
    ConfirmRescueSerializer,
    DogReportDetailSerializer,
    DogReportListSerializer,
    DogReportWriteSerializer,
    FlagSerializer,
    PhotoUploadSerializer,
    RejectRescueSerializer,
    ReportRescueSerializer,
    ReportUpdateSerializer,
    StatusChangeSerializer,
    UpdateCreateSerializer,
)
from .workflow import ACTIVE_STATUSES, IN_PROGRESS_STATUSES, can_change_status

S = DogReport.Status


def _csv_param(request, name: str, allowed: set[str]) -> list[str]:
    raw = request.query_params.get(name)
    if not raw:
        return []
    values = [v.strip() for v in raw.split(",") if v.strip()]
    bad = [v for v in values if v not in allowed]
    if bad:
        raise ValidationError({name: f"Unknown value(s): {', '.join(bad)}. Allowed: {', '.join(sorted(allowed))}."})
    return values


def _float_param(request, name: str, lo: float, hi: float):
    raw = request.query_params.get(name)
    if raw in (None, ""):
        return None
    try:
        value = float(raw)
    except ValueError:
        raise ValidationError({name: "Must be a number."}) from None
    if not lo <= value <= hi:
        raise ValidationError({name: f"Must be between {lo} and {hi}."})
    return value


def _save_photo(report: DogReport, upload, user) -> ReportPhoto:
    main, thumb = upload
    photo = ReportPhoto(report=report, uploaded_by=user)
    photo.image.save(main.name, main, save=False)
    photo.thumbnail.save(thumb.name, thumb, save=False)
    photo.save()
    return photo


LIST_PARAMS = [
    OpenApiParameter("status", OpenApiTypes.STR, description="Comma-separated, e.g. open,claimed"),
    OpenApiParameter("urgency", OpenApiTypes.STR, description="Comma-separated: low,medium,high,critical"),
    OpenApiParameter("condition", OpenApiTypes.STR, description="Comma-separated conditions"),
    OpenApiParameter("near", OpenApiTypes.STR, description="lat,lng — sort by distance from this point"),
    OpenApiParameter("radius_km", OpenApiTypes.NUMBER, description="With `near`: max distance (default 25, max 200)"),
    OpenApiParameter("bbox", OpenApiTypes.STR, description="min_lng,min_lat,max_lng,max_lat (map viewport)"),
]


class ReportViewSet(viewsets.ModelViewSet):
    """Dog reports: create, browse on a map, claim, and update until the dog is safe."""

    lookup_value_regex = "[0-9a-f-]{36}"
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    # ------------------------------------------------------------------ setup
    def get_permissions(self):
        if self.action == "create":
            return [permissions.IsAuthenticated(), IsVerifiedEmail()]
        if self.action in ("claim", "assigned", "report_rescue"):
            return [permissions.IsAuthenticated(), IsVerifiedRescuer()]
        if self.action in ("confirm_rescue", "reject_rescue", "rescue_reviews"):
            return [permissions.IsAuthenticated(), permissions.IsAdminUser()]
        if self.action in ("unclaim", "change_status", "add_photos", "flag", "mine"):
            return [permissions.IsAuthenticated()]
        if self.action == "updates" and self.request.method == "POST":
            return [permissions.IsAuthenticated()]
        if self.action in ("partial_update", "destroy"):
            return [permissions.IsAuthenticated(), ReportObjectPermission()]
        return [permissions.AllowAny()]

    def get_throttles(self):
        self.throttle_scope = {"create": "report_create", "flag": "flag", "report_rescue": "report_create"}.get(
            self.action
        )
        return super().get_throttles()

    def get_serializer_class(self):
        if self.action in ("create", "partial_update"):
            return DogReportWriteSerializer
        if self.action in ("list", "mine", "assigned"):
            return DogReportListSerializer
        return DogReportDetailSerializer

    def get_queryset(self):
        user = self.request.user
        qs = DogReport.objects.filter(is_deleted=False)
        if not (user.is_authenticated and user.can_moderate):
            visible = Q(is_hidden=False)
            if user.is_authenticated:
                visible |= Q(reporter=user)
            qs = qs.filter(visible)

        if self.action in ("list", "mine", "assigned"):
            return qs.prefetch_related(Prefetch("photos", queryset=ReportPhoto.objects.order_by("created_at")))
        return qs.select_related("reporter", "claimed_by").prefetch_related(
            "photos", Prefetch("updates", queryset=ReportUpdate.objects.select_related("author"))
        )

    def _apply_filters(self, qs):
        req = self.request
        if statuses := _csv_param(req, "status", set(S.values)):
            qs = qs.filter(status__in=statuses)
        if urgencies := _csv_param(req, "urgency", set(DogReport.Urgency.values)):
            qs = qs.filter(urgency__in=urgencies)
        if conditions := _csv_param(req, "condition", set(DogReport.Condition.values)):
            qs = qs.filter(condition__in=conditions)

        bbox = req.query_params.get("bbox")
        if bbox:
            try:
                min_lng, min_lat, max_lng, max_lat = (float(v) for v in bbox.split(","))
            except ValueError:
                raise ValidationError({"bbox": "Use min_lng,min_lat,max_lng,max_lat."}) from None
            qs = qs.filter(latitude__gte=min_lat, latitude__lte=max_lat, longitude__gte=min_lng, longitude__lte=max_lng)
        return qs

    # ------------------------------------------------------------------ CRUD
    @extend_schema(parameters=LIST_PARAMS)
    def list(self, request, *args, **kwargs):
        qs = self._apply_filters(self.get_queryset())

        near = request.query_params.get("near")
        if not near:
            page = self.paginate_queryset(qs)
            return self.get_paginated_response(self.get_serializer(page, many=True).data)

        try:
            lat, lng = (float(v) for v in near.split(","))
        except ValueError:
            raise ValidationError({"near": "Use lat,lng."}) from None
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise ValidationError({"near": "Coordinates out of range."})
        radius = _float_param(request, "radius_km", 0.1, 200) or 25.0

        min_lat, min_lng, max_lat, max_lng = bounding_box(lat, lng, radius)
        candidates = qs.filter(
            latitude__gte=min_lat, latitude__lte=max_lat, longitude__gte=min_lng, longitude__lte=max_lng
        )
        results = []
        for report in candidates:
            report.distance_km = haversine_km(lat, lng, float(report.latitude), float(report.longitude))
            if report.distance_km <= radius:
                results.append(report)
        results.sort(key=lambda r: r.distance_km)

        page = self.paginate_queryset(results)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploads = serializer.validated_data.pop("photos")
        processed = [process_photo(f) for f in uploads]  # validate every photo before saving anything

        with transaction.atomic():
            report = serializer.save(reporter=request.user)
            for item in processed:
                _save_photo(report, item, request.user)
            ReportUpdate.objects.create(report=report, author=request.user, status_to=S.OPEN, note="Report created.")

        report = self.get_queryset().get(pk=report.pk)
        data = DogReportDetailSerializer(report, context=self.get_serializer_context()).data
        return Response(data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        report = self.get_object()
        serializer = self.get_serializer(report, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        report = self.get_queryset().get(pk=report.pk)
        return Response(DogReportDetailSerializer(report, context=self.get_serializer_context()).data)

    def perform_destroy(self, instance):
        instance.is_deleted = True
        instance.save(update_fields=["is_deleted", "updated_at"])

    # ---------------------------------------------------------------- actions
    @extend_schema(request=None, responses=DogReportDetailSerializer)
    @action(detail=True, methods=["post"])
    def claim(self, request, pk=None):
        self.get_object()  # 404 / visibility check
        user = request.user
        active = DogReport.objects.filter(claimed_by=user, status__in=ACTIVE_STATUSES).count()
        if active >= settings.MAX_ACTIVE_CLAIMS_PER_RESCUER:
            raise ValidationError(
                f"You already have {active} active rescues. Finish or release one before claiming another."
            )
        with transaction.atomic():
            # Row lock: two rescuers pressing "claim" at the same time can't both win.
            report = DogReport.objects.select_for_update().get(pk=pk)
            if report.status != S.OPEN:
                return Response(
                    {"detail": "Someone else has already claimed this report."}, status=status.HTTP_409_CONFLICT
                )
            report.status = S.CLAIMED
            report.claimed_by = user
            report.claimed_at = timezone.now()
            report.save(update_fields=["status", "claimed_by", "claimed_at", "updated_at"])
            ReportUpdate.objects.create(
                report=report, author=user, status_from=S.OPEN, status_to=S.CLAIMED, note="Rescuer claimed this report."
            )
        return Response(
            DogReportDetailSerializer(self.get_queryset().get(pk=pk), context=self.get_serializer_context()).data
        )

    @extend_schema(request=None, responses=DogReportDetailSerializer)
    @action(detail=True, methods=["post"])
    def unclaim(self, request, pk=None):
        self.get_object()
        user = request.user
        with transaction.atomic():
            report = DogReport.objects.select_for_update().get(pk=pk)
            if report.status not in ACTIVE_STATUSES:
                raise ValidationError("This report isn't currently claimed.")
            if report.claimed_by_id != user.id and not user.can_moderate:
                raise PermissionDenied("Only the rescuer handling this report can release it.")
            previous = report.status
            report.status = S.OPEN
            report.claimed_by = None
            report.claimed_at = None
            report.save(update_fields=["status", "claimed_by", "claimed_at", "updated_at"])
            ReportUpdate.objects.create(
                report=report,
                author=user,
                status_from=previous,
                status_to=S.OPEN,
                note=request.data.get("note", "")[:2000] or "Rescuer released this report.",
            )
        return Response(
            DogReportDetailSerializer(self.get_queryset().get(pk=pk), context=self.get_serializer_context()).data
        )

    @extend_schema(request=StatusChangeSerializer, responses=DogReportDetailSerializer)
    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, pk=None):
        self.get_object()
        body = StatusChangeSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        new_status = body.validated_data["status"]

        with transaction.atomic():
            report = DogReport.objects.select_for_update().get(pk=pk)
            allowed, reason = can_change_status(request.user, report, new_status)
            if not allowed:
                raise PermissionDenied(reason)
            previous = report.status
            report.status = new_status
            fields = ["status", "updated_at"]
            if new_status == S.RESCUED:  # admins only (see workflow.MODERATOR_ONLY_TARGETS)
                report.rescued_at = timezone.now()
                report.rescue_verified_by = request.user
                fields += ["rescued_at", "rescue_verified_by"]
            if new_status == S.OPEN:
                report.claimed_by = None
                report.claimed_at = None
                fields += ["claimed_by", "claimed_at"]
            report.save(update_fields=fields)
            ReportUpdate.objects.create(
                report=report,
                author=request.user,
                status_from=previous,
                status_to=new_status,
                note=body.validated_data.get("note", ""),
            )
        return Response(
            DogReportDetailSerializer(self.get_queryset().get(pk=pk), context=self.get_serializer_context()).data
        )

    @extend_schema(request=UpdateCreateSerializer, responses=ReportUpdateSerializer(many=True))
    @action(detail=True, methods=["get", "post"])
    def updates(self, request, pk=None):
        report = self.get_object()
        if request.method == "GET":
            return Response(ReportUpdateSerializer(report.updates.all(), many=True, context={"request": request}).data)

        user = request.user
        if not (user.can_moderate or report.reporter_id == user.id or report.claimed_by_id == user.id):
            raise PermissionDenied("Only the reporter and the rescuer handling this report can post updates.")
        body = UpdateCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        update = ReportUpdate(report=report, author=user, note=body.validated_data.get("note", "").strip())
        if photo := body.validated_data.get("photo"):
            main, _thumb = process_photo(photo)
            update.photo.save(main.name, main, save=False)
        update.save()
        return Response(
            ReportUpdateSerializer(update, context={"request": request}).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=PhotoUploadSerializer, responses=DogReportDetailSerializer)
    @action(detail=True, methods=["post"], url_path="photos")
    def add_photos(self, request, pk=None):
        report = self.get_object()
        user = request.user
        if not (user.can_moderate or report.reporter_id == user.id or report.claimed_by_id == user.id):
            raise PermissionDenied("Only the reporter and the rescuer handling this report can add photos.")
        body = PhotoUploadSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        uploads = body.validated_data["photos"]
        if report.photos.count() + len(uploads) > settings.MAX_PHOTOS_PER_REPORT:
            raise ValidationError(f"A report can have at most {settings.MAX_PHOTOS_PER_REPORT} photos.")
        processed = [process_photo(f) for f in uploads]
        with transaction.atomic():
            for item in processed:
                _save_photo(report, item, user)
        return Response(
            DogReportDetailSerializer(self.get_queryset().get(pk=pk), context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=FlagSerializer, responses=None)
    @action(detail=True, methods=["post"])
    def flag(self, request, pk=None):
        report = self.get_object()
        if report.reporter_id == request.user.id:
            raise ValidationError("You can't flag your own report.")
        body = FlagSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                body.save(report=report, user=request.user)
        except IntegrityError:
            raise ValidationError("You've already flagged this report.") from None

        open_flags = report.flags.filter(resolved=False).count()
        if open_flags >= settings.FLAG_AUTO_HIDE_THRESHOLD and not report.is_hidden:
            report.is_hidden = True
            report.save(update_fields=["is_hidden", "updated_at"])
        return Response({"detail": "Thanks. A moderator will review this report."}, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"])
    def mine(self, request):
        qs = self.get_queryset().filter(reporter=request.user)
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    @action(detail=False, methods=["get"])
    def assigned(self, request):
        qs = self.get_queryset().filter(claimed_by=request.user)
        if request.query_params.get("active") in ("1", "true"):
            qs = qs.filter(status__in=IN_PROGRESS_STATUSES)
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    # ---------------------------------------------------------- rescue checks
    def _detail(self, pk, code=status.HTTP_200_OK):
        report = self.get_queryset().get(pk=pk)
        return Response(DogReportDetailSerializer(report, context=self.get_serializer_context()).data, status=code)

    @extend_schema(request=ReportRescueSerializer, responses=DogReportDetailSerializer)
    @action(detail=True, methods=["post"], url_path="report-rescue")
    def report_rescue(self, request, pk=None):
        """The rescuer handling the report says the dog is safe, with a photo as proof.
        The report waits as `rescue_pending` until an admin checks the photo."""
        report = self.get_object()
        if report.claimed_by_id != request.user.id:
            raise PermissionDenied("Only the rescuer handling this report can report the rescue.")
        body = ReportRescueSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        photo = process_photo(body.validated_data["photo"])
        try:
            rescue.report_rescue(pk, request.user, photo, body.validated_data.get("note", ""))
        except rescue.RescueError as exc:
            raise ValidationError(str(exc)) from None
        return self._detail(pk)

    @extend_schema(request=ConfirmRescueSerializer, responses=DogReportDetailSerializer)
    @action(detail=True, methods=["post"], url_path="confirm-rescue")
    def confirm_rescue(self, request, pk=None):
        """Admin: the proof photo checks out. The report becomes `rescued` and leaves the map."""
        self.get_object()
        body = ConfirmRescueSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            rescue.confirm_rescue(pk, request.user, body.validated_data.get("note", ""))
        except rescue.RescueError as exc:
            raise ValidationError(str(exc)) from None
        return self._detail(pk)

    @extend_schema(request=RejectRescueSerializer, responses=DogReportDetailSerializer)
    @action(detail=True, methods=["post"], url_path="reject-rescue")
    def reject_rescue(self, request, pk=None):
        """Admin: the proof isn't enough. The report goes back to the rescuer (`claimed`) with the reason."""
        self.get_object()
        body = RejectRescueSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            rescue.reject_rescue(pk, request.user, body.validated_data["reason"])
        except rescue.RescueError as exc:
            raise ValidationError(str(exc)) from None
        return self._detail(pk)

    @action(detail=False, methods=["get"], url_path="rescue-reviews")
    def rescue_reviews(self, request):
        """Admin: reports whose rescue is waiting for a photo check, oldest first."""
        qs = self.get_queryset().filter(status=S.RESCUE_PENDING).order_by("rescue_reported_at")
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)
