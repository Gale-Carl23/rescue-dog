"""Every endpoint, called by every kind of user, with the status code each one must get.

Roles:
    anon        not logged in
    unverified  logged in, email not verified yet
    reporter    an ordinary user who did not post this report
    owner       the user who posted this report
    rescuer     a verified rescuer who is not handling this report
    handler     the verified rescuer who claimed this report
    staff       an admin

The second half checks that the permission hints the API sends with a report (which the web app
uses to show or hide buttons) say exactly what the endpoints then allow.
"""

import pytest

from conftest import make_jpeg

pytestmark = pytest.mark.django_db

REPORTS = "/api/v1/reports/"
ROLES = ["anon", "unverified", "reporter", "owner", "rescuer", "handler", "staff"]


@pytest.fixture
def world(api, make_user, create_report):
    people = {
        "anon": None,
        "owner": make_user(phone="+10000000009"),
        "unverified": make_user(verified=False),
        "reporter": make_user(),
        "rescuer": make_user(role="rescuer", organization="Other Team"),
        "handler": make_user(role="rescuer", organization="Paws Team"),
        "staff": make_user(staff=True),
    }

    def build(state: str) -> str:
        """A report by `owner`, moved to `state` through the API itself."""
        rid = create_report(people["owner"])["id"]
        if state in ("claimed", "rescue_pending"):
            api.force_authenticate(people["handler"])
            assert api.post(f"{REPORTS}{rid}/claim/").status_code == 200
            if state == "rescue_pending":
                res = api.post(f"{REPORTS}{rid}/report-rescue/", {"photo": make_jpeg()}, format="multipart")
                assert res.status_code == 200, res.data
            api.force_authenticate(None)
        return rid

    return people, build


def call(api, user, method, url, body=None):
    api.force_authenticate(user)
    if body is None:
        return getattr(api, method)(url)
    body = body() if callable(body) else body
    has_file = any(hasattr(v, "read") or isinstance(v, list) for v in body.values())
    return getattr(api, method)(url, body, format="multipart" if has_file else "json")


def expect(default, anon=401, **overrides):
    codes = {role: default for role in ROLES}
    codes["anon"] = anon
    codes.update(overrides)
    return codes


def new_report_body():
    return {
        "description": "Thin dog sleeping by the market entrance, limping on the front leg.",
        "condition": "injured",
        "urgency": "medium",
        "latitude": "14.600100",
        "longitude": "120.984900",
        "photos": [make_jpeg()],
    }


# (name, report state, method, path under /reports/, body, expected code per role)
CASES = [
    # ------------------------------------------------------------- reading
    ("list", "open", "get", "", None, expect(200, anon=200)),
    ("list-filtered", "open", "get", "?status=open,claimed&urgency=high", None, expect(200, anon=200)),
    ("list-near", "open", "get", "?near=14.6,120.98&radius_km=5", None, expect(200, anon=200)),
    ("detail", "open", "get", "{id}/", None, expect(200, anon=200)),
    ("detail-claimed", "claimed", "get", "{id}/", None, expect(200, anon=200)),
    ("timeline", "claimed", "get", "{id}/updates/", None, expect(200, anon=200)),
    ("mine", "open", "get", "mine/", None, expect(200)),
    ("assigned", "claimed", "get", "assigned/?active=1", None, expect(403, rescuer=200, handler=200)),
    ("rescue-reviews", "rescue_pending", "get", "rescue-reviews/", None, expect(403, staff=200)),
    # ------------------------------------------------------------- creating and editing
    ("create", "open", "post", "", new_report_body, expect(201, unverified=403)),
    ("edit-open", "open", "patch", "{id}/", {"landmark": "Red gate"}, expect(403, owner=200, staff=200)),
    ("edit-claimed", "claimed", "patch", "{id}/", {"landmark": "Red gate"}, expect(403, staff=200)),
    ("delete-open", "open", "delete", "{id}/", None, expect(403, owner=204, staff=204)),
    ("delete-claimed", "claimed", "delete", "{id}/", None, expect(403, staff=204)),
    # ------------------------------------------------------------- claiming
    ("claim-open", "open", "post", "{id}/claim/", None, expect(403, rescuer=200, handler=200)),
    ("claim-taken", "claimed", "post", "{id}/claim/", None, expect(403, rescuer=409, handler=409)),
    ("unclaim", "claimed", "post", "{id}/unclaim/", None, expect(403, handler=200, staff=200)),
    ("unclaim-not-claimed", "open", "post", "{id}/unclaim/", None, expect(400)),
    # ------------------------------------------------------------- status changes
    ("status-en-route", "claimed", "post", "{id}/status/", {"status": "en_route"}, expect(403, handler=200, staff=200)),
    ("status-rescued", "claimed", "post", "{id}/status/", {"status": "rescued"}, expect(403, staff=200)),
    ("status-close-open", "open", "post", "{id}/status/", {"status": "closed"}, expect(403, owner=200, staff=200)),
    ("status-skip-ahead", "open", "post", "{id}/status/", {"status": "rescued"}, expect(403)),
    ("status-pending-direct", "claimed", "post", "{id}/status/", {"status": "rescue_pending"}, expect(403)),
    ("status-unknown", "open", "post", "{id}/status/", {"status": "flying"}, expect(400)),
    # ------------------------------------------------------------- updates, photos, flags
    (
        "post-update",
        "claimed",
        "post",
        "{id}/updates/",
        {"note": "Spotted near the bakery."},
        expect(403, owner=201, handler=201, staff=201),
    ),
    (
        "post-update-photo",
        "claimed",
        "post",
        "{id}/updates/",
        lambda: {"note": "Photo", "photo": make_jpeg()},
        expect(403, owner=201, handler=201, staff=201),
    ),
    (
        "add-photos",
        "claimed",
        "post",
        "{id}/photos/",
        lambda: {"photos": [make_jpeg()]},
        expect(403, owner=201, handler=201, staff=201),
    ),
    ("flag", "open", "post", "{id}/flag/", {"reason": "spam"}, expect(201, owner=400)),
    ("flag-bad-reason", "open", "post", "{id}/flag/", {"reason": "boring"}, expect(400)),
    # ------------------------------------------------------------- checked rescues
    (
        "report-rescue",
        "claimed",
        "post",
        "{id}/report-rescue/",
        lambda: {"photo": make_jpeg(), "note": "Safe at the clinic."},
        expect(403, handler=200),
    ),
    ("report-rescue-no-photo", "claimed", "post", "{id}/report-rescue/", {"note": "Safe"}, expect(403, handler=400)),
    (
        "report-rescue-open",
        "open",
        "post",
        "{id}/report-rescue/",
        lambda: {"photo": make_jpeg()},
        expect(403),
    ),
    ("confirm-rescue", "rescue_pending", "post", "{id}/confirm-rescue/", {"note": "OK"}, expect(403, staff=200)),
    ("confirm-not-pending", "claimed", "post", "{id}/confirm-rescue/", {}, expect(403, staff=400)),
    (
        "reject-rescue",
        "rescue_pending",
        "post",
        "{id}/reject-rescue/",
        {"reason": "Photo is too blurry."},
        expect(403, staff=200),
    ),
    ("reject-no-reason", "rescue_pending", "post", "{id}/reject-rescue/", {}, expect(403, staff=400)),
]


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize(("name", "state", "method", "path", "body", "codes"), CASES, ids=[c[0] for c in CASES])
def test_endpoint_matrix(api, world, role, name, state, method, path, body, codes):
    people, build = world
    rid = build(state)
    res = call(api, people[role], method, REPORTS + path.format(id=rid), body)
    assert res.status_code == codes[role], getattr(res, "data", res.content)


AUTH_CASES = [
    ("me", "get", "/api/v1/auth/me/", None, expect(200)),
    ("me-update", "patch", "/api/v1/auth/me/", {"first_name": "Sam"}, expect(200)),
    ("applications", "get", "/api/v1/auth/rescuer-applications/", None, expect(200)),
    ("logout", "post", "/api/v1/auth/logout/", None, expect(204, anon=204)),
]


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize(("name", "method", "url", "body", "codes"), AUTH_CASES, ids=[c[0] for c in AUTH_CASES])
def test_auth_endpoint_matrix(api, world, role, name, method, url, body, codes):
    people, _build = world
    res = call(api, people[role], method, url, body)
    assert res.status_code == codes[role], getattr(res, "data", res.content)


# ---------------------------------------------------------------- what each role can read
@pytest.mark.parametrize("role", ROLES)
def test_location_and_contact_visibility(api, world, role):
    people, build = world
    rid = build("claimed")
    data = call(api, people[role], "get", f"{REPORTS}{rid}/").data
    exact = role in ("owner", "rescuer", "handler", "staff")
    assert data["location_is_approximate"] is (not exact)
    sees_contact = role in ("handler", "staff")
    assert (data["reporter_contact"] is not None) is sees_contact
    if sees_contact:
        assert data["reporter_contact"]["phone"] == "+10000000009"


# ---------------------------------------------------------------- hints match the endpoints
HINT_ACTIONS = {
    "can_edit": ("patch", "{id}/", {"landmark": "Red gate"}),
    "can_claim": ("post", "{id}/claim/", None),
    "can_unclaim": ("post", "{id}/unclaim/", None),
    "can_post_update": ("post", "{id}/updates/", {"note": "Still here."}),
    "can_flag": ("post", "{id}/flag/", {"reason": "spam"}),
    "can_report_rescue": ("post", "{id}/report-rescue/", lambda: {"photo": make_jpeg()}),
    "can_review_rescue": ("post", "{id}/confirm-rescue/", {}),
}


@pytest.mark.parametrize("hint", HINT_ACTIONS)
@pytest.mark.parametrize("state", ["open", "claimed", "rescue_pending"])
@pytest.mark.parametrize("role", ROLES)
def test_permission_hints_match_the_api(api, world, role, state, hint):
    people, build = world
    rid = build(state)
    user = people[role]
    hints = call(api, user, "get", f"{REPORTS}{rid}/").data["permissions"]
    method, path, body = HINT_ACTIONS[hint]
    res = call(api, user, method, REPORTS + path.format(id=rid), body)
    allowed = 200 <= res.status_code < 300
    assert hints[hint] is allowed, f"{role} on a {state} report: hint {hint}={hints[hint]}, API {res.status_code}"
