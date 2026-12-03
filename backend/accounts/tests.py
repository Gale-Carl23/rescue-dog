import re

import pytest
from django.core import mail

from accounts.models import RescuerApplication, User

pytestmark = pytest.mark.django_db


def _link_params(body: str) -> dict:
    uid = re.search(r"uid=([\w-]+)", body).group(1)
    token = re.search(r"token=([\w-]+)", body).group(1)
    return {"uid": uid, "token": token}


def test_register_sends_verification_and_verify_works(api, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        res = api.post(
            "/api/v1/auth/register/",
            {
                "email": "New.Person@Example.com",
                "password": "Str0ng-pass-123",
                "first_name": "Ana",
            },
        )
    assert res.status_code == 201
    user = User.objects.get(email="new.person@example.com")  # stored lower-case
    assert not user.email_verified
    assert len(mail.outbox) == 1

    res = api.post("/api/v1/auth/verify-email/", _link_params(mail.outbox[0].body))
    assert res.status_code == 200
    user.refresh_from_db()
    assert user.email_verified


def test_register_rejects_weak_password_and_duplicate_email(api, reporter):
    assert api.post("/api/v1/auth/register/", {"email": "a@b.com", "password": "12345678"}).status_code == 400
    res = api.post("/api/v1/auth/register/", {"email": reporter.email.upper(), "password": "Str0ng-pass-123"})
    assert res.status_code == 400


def test_login_sets_httponly_refresh_cookie_and_refresh_rotates(api, reporter):
    res = api.post("/api/v1/auth/token/", {"email": reporter.email.upper(), "password": "Str0ng-pass-123"})
    assert res.status_code == 200
    assert "access" in res.data and "refresh" not in res.data
    cookie = res.cookies["rd_refresh"]
    assert cookie["httponly"]
    first_refresh = cookie.value

    res = api.post("/api/v1/auth/token/refresh/")
    assert res.status_code == 200
    assert "access" in res.data
    assert res.cookies["rd_refresh"].value != first_refresh

    # The old refresh token was blacklisted by rotation.
    api.cookies["rd_refresh"] = first_refresh
    assert api.post("/api/v1/auth/token/refresh/").status_code == 401


def test_logout_blacklists_refresh(api, reporter):
    api.post("/api/v1/auth/token/", {"email": reporter.email, "password": "Str0ng-pass-123"})
    token = api.cookies["rd_refresh"].value
    assert api.post("/api/v1/auth/logout/").status_code == 204
    api.cookies["rd_refresh"] = token
    assert api.post("/api/v1/auth/token/refresh/").status_code == 401


def test_refresh_without_cookie_is_401(api):
    assert api.post("/api/v1/auth/token/refresh/").status_code == 401


def test_me_cannot_escalate_role(api, reporter):
    api.force_authenticate(reporter)
    res = api.patch(
        "/api/v1/auth/me/", {"role": "rescuer", "is_staff": True, "email_verified": False, "phone": "+639171234567"}
    )
    assert res.status_code == 200
    reporter.refresh_from_db()
    assert reporter.role == "reporter" and not reporter.is_staff and reporter.email_verified
    assert reporter.phone == "+639171234567"


def test_password_reset_flow_does_not_leak_accounts(api, reporter):
    assert api.post("/api/v1/auth/password-reset/", {"email": "nobody@example.com"}).status_code == 200
    assert len(mail.outbox) == 0
    assert api.post("/api/v1/auth/password-reset/", {"email": reporter.email}).status_code == 200
    params = _link_params(mail.outbox[0].body)
    res = api.post("/api/v1/auth/password-reset/confirm/", {**params, "new_password": "An0ther-strong-pw"})
    assert res.status_code == 200
    reporter.refresh_from_db()
    assert reporter.check_password("An0ther-strong-pw")
    # Link is single-use: the password hash changed, so the token is no longer valid.
    res = api.post("/api/v1/auth/password-reset/confirm/", {**params, "new_password": "Yet-an0ther-pw!"})
    assert res.status_code == 400


def test_rescuer_application_once_while_pending(api, reporter):
    api.force_authenticate(reporter)
    body = {"organization": "Paws", "message": "I foster dogs in Quezon City."}
    assert api.post("/api/v1/auth/rescuer-applications/", body).status_code == 201
    assert api.post("/api/v1/auth/rescuer-applications/", body).status_code == 400
    assert RescuerApplication.objects.filter(user=reporter).count() == 1


def test_login_is_throttled(api, reporter, settings):
    for _ in range(5):
        api.post("/api/v1/auth/token/", {"email": reporter.email, "password": "wrong"})
    res = api.post("/api/v1/auth/token/", {"email": reporter.email, "password": "Str0ng-pass-123"})
    assert res.status_code == 429
