from django.contrib.auth import password_validation
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import RescuerApplication, User


class UserSerializer(serializers.ModelSerializer):
    is_verified_rescuer = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "phone",
            "role",
            "email_verified",
            "is_verified_rescuer",
            "is_staff",
            "organization",
            "base_latitude",
            "base_longitude",
            "service_radius_km",
            "date_joined",
        ]
        read_only_fields = ["id", "email", "role", "email_verified", "is_staff", "date_joined"]

    def validate(self, attrs):
        lat = attrs.get("base_latitude", getattr(self.instance, "base_latitude", None))
        lng = attrs.get("base_longitude", getattr(self.instance, "base_longitude", None))
        if (lat is None) != (lng is None):
            raise serializers.ValidationError("Set both base_latitude and base_longitude, or neither.")
        return attrs


class PublicUserSerializer(serializers.ModelSerializer):
    """What other users may see about someone (no contact details)."""

    display_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "display_name", "organization"]

    def get_display_name(self, obj) -> str:
        return obj.first_name or "Anonymous"


class ContactUserSerializer(PublicUserSerializer):
    """Contact details, only shown to the rescuer handling a report and to moderators."""

    class Meta(PublicUserSerializer.Meta):
        fields = PublicUserSerializer.Meta.fields + ["first_name", "last_name", "email", "phone"]


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    class Meta:
        model = User
        fields = ["email", "password", "first_name", "last_name", "phone"]

    def validate_email(self, value):
        value = value.lower().strip()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate(self, attrs):
        candidate = User(
            email=attrs["email"], first_name=attrs.get("first_name", ""), last_name=attrs.get("last_name", "")
        )
        password_validation.validate_password(attrs["password"], user=candidate)
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class EmailTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        attrs[self.username_field] = attrs[self.username_field].lower().strip()
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField()


class UidTokenSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(UidTokenSerializer):
    new_password = serializers.CharField(write_only=True, style={"input_type": "password"})


class RescuerApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = RescuerApplication
        fields = ["id", "organization", "message", "status", "created_at", "reviewed_at"]
        read_only_fields = ["id", "status", "created_at", "reviewed_at"]

    def validate(self, attrs):
        user = self.context["request"].user
        if user.is_verified_rescuer:
            raise serializers.ValidationError("You are already a verified rescuer.")
        if user.rescuer_applications.filter(status=RescuerApplication.Status.PENDING).exists():
            raise serializers.ValidationError("You already have an application waiting for review.")
        return attrs
