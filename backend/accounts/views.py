from django.conf import settings
from django.contrib.auth import password_validation
from django.contrib.auth.signals import user_logged_in
from django.db import transaction
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import RescuerApplication, User
from .serializers import (
    DetailSerializer,
    EmailTokenObtainPairSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    RescuerApplicationSerializer,
    UidTokenSerializer,
    UserSerializer,
)
from .tokens import (
    decode_uid,
    email_verification_token,
    password_reset_token,
    send_password_reset_email,
    send_verification_email,
)


def _set_refresh_cookie(response, refresh: str) -> None:
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME,
        refresh,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        path=settings.REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response) -> None:
    response.delete_cookie(
        settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    throttle_scope = "register"

    def perform_create(self, serializer):
        user = serializer.save()
        transaction.on_commit(lambda: send_verification_email(user))

    def create(self, request, *args, **kwargs):
        super().create(request, *args, **kwargs)
        return Response(
            {"detail": "Account created. Check your email for a verification link."},
            status=status.HTTP_201_CREATED,
        )


class LoginView(TokenObtainPairView):
    """Returns the access token in the body; the refresh token goes into an httpOnly cookie."""

    serializer_class = EmailTokenObtainPairSerializer
    throttle_scope = "login"

    def get_serializer_context(self):
        # django-axes records failures and lockouts on the plain Django request, so hand
        # authenticate() that object rather than DRF's wrapper.
        context = super().get_serializer_context()
        context["request"] = self.request._request
        return context

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as e:
            raise InvalidToken(e.args[0]) from e
        # SimpleJWT doesn't send Django's login signal; send it so last_login is updated and
        # django-axes clears this account's failed-attempt counter.
        user_logged_in.send(sender=serializer.user.__class__, request=request._request, user=serializer.user)
        data = dict(serializer.validated_data)
        refresh = data.pop("refresh")
        response = Response(data)
        _set_refresh_cookie(response, refresh)
        return response


class RefreshView(APIView):
    """Issues a new access token from the refresh cookie (and rotates the cookie)."""

    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        request=None,
        responses={
            200: inline_serializer("AccessToken", {"access": serializers.CharField()}),
            401: OpenApiResponse(description="No valid refresh cookie"),
        },
    )
    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if not raw:
            return Response({"detail": "Not logged in."}, status=status.HTTP_401_UNAUTHORIZED)
        serializer = TokenRefreshSerializer(data={"refresh": raw})
        try:
            serializer.is_valid(raise_exception=True)
        except (InvalidToken, TokenError):
            response = Response({"detail": "Session expired."}, status=status.HTTP_401_UNAUTHORIZED)
            _clear_refresh_cookie(response)
            return response
        data = dict(serializer.validated_data)
        response = Response({"access": data["access"]})
        if "refresh" in data:
            _set_refresh_cookie(response, data["refresh"])
        return response


class LogoutView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if raw:
            try:
                RefreshToken(raw).blacklist()
            except TokenError:
                pass
        response = Response(status=status.HTTP_204_NO_CONTENT)
        _clear_refresh_cookie(response)
        return response


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user


class VerifyEmailView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(request=UidTokenSerializer, responses=DetailSerializer)
    def post(self, request):
        serializer = UidTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = decode_uid(serializer.validated_data["uid"])
        if user is None or not email_verification_token.check_token(user, serializer.validated_data["token"]):
            return Response({"detail": "This link is invalid or has expired."}, status=status.HTTP_400_BAD_REQUEST)
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        return Response({"detail": "Email verified."})


class ResendVerificationView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "password_reset"

    @extend_schema(request=None, responses=DetailSerializer)
    def post(self, request):
        if request.user.email_verified:
            return Response({"detail": "Email is already verified."})
        send_verification_email(request.user)
        return Response({"detail": "Verification email sent."})


class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_scope = "password_reset"

    @extend_schema(request=PasswordResetRequestSerializer, responses=DetailSerializer)
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=serializer.validated_data["email"], is_active=True).first()
        if user:
            send_password_reset_email(user)
        # Same answer whether or not the account exists, so emails can't be probed.
        return Response({"detail": "If that account exists, a reset link has been sent."})


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_scope = "password_reset"

    @extend_schema(request=PasswordResetConfirmSerializer, responses=DetailSerializer)
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = decode_uid(serializer.validated_data["uid"])
        if user is None or not password_reset_token.check_token(user, serializer.validated_data["token"]):
            return Response({"detail": "This link is invalid or has expired."}, status=status.HTTP_400_BAD_REQUEST)
        password = serializer.validated_data["new_password"]
        password_validation.validate_password(password, user=user)
        user.set_password(password)
        user.save(update_fields=["password"])
        return Response({"detail": "Password updated. You can log in now."})


class RescuerApplicationView(generics.ListCreateAPIView):
    serializer_class = RescuerApplicationSerializer
    permission_classes = [permissions.IsAuthenticated]

    queryset = RescuerApplication.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation
            return RescuerApplication.objects.none()
        return RescuerApplication.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
