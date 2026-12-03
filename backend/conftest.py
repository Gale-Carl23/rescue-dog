import io

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient


@pytest.fixture(autouse=True)
def _isolate(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    cache.clear()  # throttle counters
    yield
    cache.clear()


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def make_user(db):
    from accounts.models import User

    counter = {"n": 0}

    def _make(role="reporter", verified=True, staff=False, **extra):
        counter["n"] += 1
        return User.objects.create_user(
            email=extra.pop("email", f"user{counter['n']}@example.com"),
            password=extra.pop("password", "Str0ng-pass-123"),
            first_name=extra.pop("first_name", f"User{counter['n']}"),
            role=role,
            email_verified=verified,
            is_staff=staff,
            **extra,
        )

    return _make


@pytest.fixture
def reporter(make_user):
    return make_user(phone="+10000000001")


@pytest.fixture
def rescuer(make_user):
    return make_user(role="rescuer", organization="Paws Team")


@pytest.fixture
def moderator(make_user):
    return make_user(staff=True)


def make_jpeg(name="dog.jpg", size=(800, 600), with_gps_exif=True) -> SimpleUploadedFile:
    img = Image.new("RGB", size, (180, 120, 60))
    buf = io.BytesIO()
    if with_gps_exif:
        exif = Image.Exif()
        exif[0x010F] = "PhoneMaker"  # Make
        gps = {1: "N", 2: (14.0, 35.0, 0.0), 3: "E", 4: (121.0, 0.0, 0.0)}
        exif[0x8825] = gps  # GPSInfo
        img.save(buf, format="JPEG", exif=exif)
    else:
        img.save(buf, format="JPEG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


@pytest.fixture
def jpeg():
    return make_jpeg


@pytest.fixture
def report_payload(jpeg):
    def _payload(**overrides):
        data = {
            "description": "Brown dog with a hurt leg, hiding under a parked jeep.",
            "condition": "injured",
            "urgency": "high",
            "latitude": "14.599512",
            "longitude": "120.984222",
            "landmark": "Beside the blue gate",
            "photos": [jpeg()],
        }
        data.update(overrides)
        return data

    return _payload


@pytest.fixture
def create_report(api, report_payload):
    def _create(user, **overrides):
        api.force_authenticate(user)
        res = api.post("/api/v1/reports/", report_payload(**overrides), format="multipart")
        api.force_authenticate(None)
        assert res.status_code == 201, res.data
        return res.data

    return _create
