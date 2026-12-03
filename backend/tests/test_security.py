"""Security checks across the whole API: headers, lockout, authorization, input handling."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from accounts.checks import production_settings
from reports.models import DogReport

pytestmark = pytest.mark.django_db
REPORTS = "/api/v1/reports/"
FAKE_ID = "00000000-0000-0000-0000-000000000000"


# ---------------------------------------------------------------- headers
def test_security_headers_on_api_responses(api):
    res = api.get(REPORTS)
    csp = res.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp and "object-src 'none'" in csp
    assert "'unsafe-inline'" not in csp
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["Referrer-Policy"] == "same-origin"
    assert res.headers["Cross-Origin-Opener-Policy"] == "same-origin"
    assert "geolocation=()" in res.headers["Permissions-Policy"]
    assert res.headers["Cache-Control"] == "no-store"  # per-user data must not be cached


def test_refresh_cookie_flags(api, reporter):
    res = api.post("/api/v1/auth/token/", {"email": reporter.email, "password": "Str0ng-pass-123"})
    cookie = res.cookies["rd_refresh"]
    assert cookie["httponly"] and cookie["samesite"] == "Lax" and cookie["path"] == "/api/v1/auth/"


# ---------------------------------------------------------------- brute force
@override_settings(AXES_FAILURE_LIMIT=3)
def test_repeated_failed_logins_lock_the_account_for_that_ip(api, reporter, make_user):
    for _ in range(2):
        assert api.post("/api/v1/auth/token/", {"email": reporter.email, "password": "wrong"}).status_code == 401
    # The failure that reaches the limit is answered with the lockout itself.
    assert api.post("/api/v1/auth/token/", {"email": reporter.email, "password": "wrong"}).status_code == 429
    # Even the right password is refused while locked out.
    res = api.post("/api/v1/auth/token/", {"email": reporter.email, "password": "Str0ng-pass-123"})
    assert res.status_code == 429
    assert res.json()["code"] == "locked_out"
    # Other accounts from the same IP are unaffected.
    other = make_user()
    assert api.post("/api/v1/auth/token/", {"email": other.email, "password": "Str0ng-pass-123"}).status_code == 200


def test_successful_login_resets_failure_count(api, reporter, settings):
    settings.AXES_FAILURE_LIMIT = 3
    for _ in range(2):
        api.post("/api/v1/auth/token/", {"email": reporter.email, "password": "wrong"})
    assert api.post("/api/v1/auth/token/", {"email": reporter.email, "password": "Str0ng-pass-123"}).status_code == 200
    api.post("/api/v1/auth/token/", {"email": reporter.email, "password": "wrong"})
    assert api.post("/api/v1/auth/token/", {"email": reporter.email, "password": "Str0ng-pass-123"}).status_code == 200


def test_report_creation_is_rate_limited(api, reporter, report_payload):
    api.force_authenticate(reporter)
    codes = [api.post(REPORTS, report_payload(), format="multipart").status_code for _ in range(11)]
    assert codes[:10] == [201] * 10
    assert codes[10] == 429


# ---------------------------------------------------------------- authorization
WRITE_ENDPOINTS = [
    ("post", REPORTS),
    ("patch", f"{REPORTS}{FAKE_ID}/"),
    ("delete", f"{REPORTS}{FAKE_ID}/"),
    ("post", f"{REPORTS}{FAKE_ID}/claim/"),
    ("post", f"{REPORTS}{FAKE_ID}/unclaim/"),
    ("post", f"{REPORTS}{FAKE_ID}/status/"),
    ("post", f"{REPORTS}{FAKE_ID}/updates/"),
    ("post", f"{REPORTS}{FAKE_ID}/photos/"),
    ("post", f"{REPORTS}{FAKE_ID}/flag/"),
    ("post", f"{REPORTS}{FAKE_ID}/report-rescue/"),
    ("post", f"{REPORTS}{FAKE_ID}/confirm-rescue/"),
    ("post", f"{REPORTS}{FAKE_ID}/reject-rescue/"),
    ("get", f"{REPORTS}rescue-reviews/"),
    ("get", f"{REPORTS}mine/"),
    ("get", f"{REPORTS}assigned/"),
    ("get", "/api/v1/auth/me/"),
    ("patch", "/api/v1/auth/me/"),
    ("get", "/api/v1/auth/rescuer-applications/"),
    ("post", "/api/v1/auth/rescuer-applications/"),
    ("post", "/api/v1/auth/verify-email/resend/"),
]


@pytest.mark.parametrize(("method", "url"), WRITE_ENDPOINTS)
def test_protected_endpoints_reject_anonymous(api, method, url):
    assert getattr(api, method)(url).status_code == 401


@pytest.mark.parametrize("header", ["Bearer not-a-jwt", "Bearer eyJhbGciOiJub25lIn0.eyJ1c2VyX2lkIjoxfQ."])
def test_forged_tokens_rejected(api, reporter, header):
    api.credentials(HTTP_AUTHORIZATION=header)
    assert api.get("/api/v1/auth/me/").status_code == 401


def test_client_cannot_set_protected_report_fields(api, reporter, rescuer, report_payload):
    api.force_authenticate(reporter)
    payload = report_payload(status="rescued", claimed_by=rescuer.id, reporter=rescuer.id, is_hidden="true")
    res = api.post(REPORTS, payload, format="multipart")
    assert res.status_code == 201
    report = DogReport.objects.get(pk=res.data["id"])
    assert report.status == "open" and report.claimed_by is None and report.reporter == reporter
    assert not report.is_hidden


def test_hidden_report_not_listed_for_others(api, reporter, make_user, create_report):
    rid = create_report(reporter)["id"]
    DogReport.objects.filter(pk=rid).update(is_hidden=True)
    api.force_authenticate(make_user())
    assert api.get(REPORTS).data["count"] == 0
    assert api.get(f"{REPORTS}{rid}/").status_code == 404


def test_unknown_report_id_formats_are_404(api):
    assert api.get(f"{REPORTS}1/").status_code == 404
    assert api.get(f"{REPORTS}../../etc/passwd/").status_code == 404


# ---------------------------------------------------------------- input handling
@pytest.mark.parametrize(
    "params",
    [
        {"status": "open' OR '1'='1"},
        {"urgency": "high;DROP TABLE reports_dogreport"},
        {"bbox": "1,2,3"},
        {"bbox": "a,b,c,d"},
        {"near": "999,999"},
        {"near": "14.6"},
        {"near": "14.6,120.9", "radius_km": "100000"},
        {"near": "14.6,120.9", "radius_km": "abc"},
    ],
)
def test_bad_query_parameters_return_400(api, params):
    assert api.get(REPORTS, params).status_code == 400


def test_oversized_photo_rejected(api, reporter, report_payload):
    api.force_authenticate(reporter)
    big = SimpleUploadedFile("big.jpg", b"\xff\xd8" + b"0" * (8 * 1024 * 1024 + 10), content_type="image/jpeg")
    res = api.post(REPORTS, report_payload(photos=[big]), format="multipart")
    assert res.status_code == 400
    assert DogReport.objects.count() == 0


def test_too_many_photos_rejected(api, reporter, report_payload, jpeg):
    api.force_authenticate(reporter)
    res = api.post(REPORTS, report_payload(photos=[jpeg() for _ in range(6)]), format="multipart")
    assert res.status_code == 400


def test_svg_with_script_rejected(api, reporter, report_payload):
    svg = SimpleUploadedFile(
        "dog.jpg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', content_type="image/jpeg"
    )
    api.force_authenticate(reporter)
    assert api.post(REPORTS, report_payload(photos=[svg]), format="multipart").status_code == 400


def test_description_html_is_stored_as_text_not_executed(api, reporter, create_report):
    report = create_report(reporter, description="<img src=x onerror=alert(1)> dog near the gate")
    # The API returns JSON (never HTML), and React escapes it when rendering.
    res = api.get(f"{REPORTS}{report['id']}/")
    assert res.headers["Content-Type"].startswith("application/json")
    assert res.data["description"].startswith("<img")


# ---------------------------------------------------------------- deploy checks
def test_deploy_checks_flag_unsafe_production_settings(settings):
    settings.DEBUG = False
    settings.ADMIN_URL = "admin/"
    settings.FRONTEND_URL = "http://rescuedog.example.com"
    ids = {issue.id for issue in production_settings(None)}
    assert {"rescuedog.W001", "rescuedog.W004"} <= ids


def test_deploy_checks_pass_for_safe_production_settings(settings, monkeypatch):
    settings.DEBUG = False
    settings.ADMIN_URL = "manage-8f3k2/"
    settings.FRONTEND_URL = "https://rescuedog.example.com"
    monkeypatch.setitem(settings.DATABASES["default"], "ENGINE", "django.db.backends.postgresql")
    assert production_settings(None) == []
