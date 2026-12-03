import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from reports.models import DogReport, ReportPhoto

pytestmark = pytest.mark.django_db
URL = "/api/v1/reports/"


# ---------------------------------------------------------------- creating
def test_create_report_with_photo(api, reporter, report_payload):
    api.force_authenticate(reporter)
    res = api.post(URL, report_payload(), format="multipart")
    assert res.status_code == 201, res.data
    assert res.data["status"] == "open"
    assert len(res.data["photos"]) == 1
    assert res.data["permissions"]["is_owner"]
    assert res.data["updates"][0]["status_to"] == "open"


def test_guest_and_unverified_users_cannot_create(api, make_user, report_payload):
    assert api.post(URL, report_payload(), format="multipart").status_code == 401
    api.force_authenticate(make_user(verified=False))
    assert api.post(URL, report_payload(), format="multipart").status_code == 403


def test_photo_required_and_validated(api, reporter, report_payload):
    api.force_authenticate(reporter)
    res = api.post(URL, report_payload(photos=[]), format="multipart")
    assert res.status_code == 400

    fake = SimpleUploadedFile("dog.jpg", b"<?php echo 'not an image'; ?>", content_type="image/jpeg")
    res = api.post(URL, report_payload(photos=[fake]), format="multipart")
    assert res.status_code == 400
    assert DogReport.objects.count() == 0


def test_gif_rejected(api, reporter, report_payload):
    buf = io.BytesIO()
    Image.new("RGB", (10, 10)).save(buf, format="GIF")
    gif = SimpleUploadedFile("dog.gif", buf.getvalue(), content_type="image/gif")
    api.force_authenticate(reporter)
    assert api.post(URL, report_payload(photos=[gif]), format="multipart").status_code == 400


def test_exif_gps_is_stripped_and_image_resized(api, reporter, report_payload, jpeg):
    api.force_authenticate(reporter)
    res = api.post(URL, report_payload(photos=[jpeg(size=(3000, 2000), with_gps_exif=True)]), format="multipart")
    assert res.status_code == 201
    photo = ReportPhoto.objects.get()
    with Image.open(photo.image.path) as img:
        assert not img.getexif()  # no EXIF at all, so no GPS
        assert max(img.size) == 1600
    with Image.open(photo.thumbnail.path) as thumb:
        assert max(thumb.size) == 400
    assert photo.image.name.endswith(".jpg") and "dog" not in photo.image.name


def test_invalid_coordinates_rejected(api, reporter, report_payload):
    api.force_authenticate(reporter)
    assert api.post(URL, report_payload(latitude="95"), format="multipart").status_code == 400
    assert api.post(URL, report_payload(longitude="-181"), format="multipart").status_code == 400


# ---------------------------------------------------------------- privacy
def test_guest_sees_blurred_location_rescuer_sees_exact(api, reporter, rescuer, create_report):
    report = create_report(reporter)
    guest = api.get(f"{URL}{report['id']}/").data
    assert guest["location_is_approximate"]
    assert guest["latitude"] != "14.599512" and guest["landmark"] == ""
    assert guest["reporter_contact"] is None

    api.force_authenticate(rescuer)
    exact = api.get(f"{URL}{report['id']}/").data
    assert not exact["location_is_approximate"]
    assert exact["latitude"] == "14.599512" and exact["landmark"] == "Beside the blue gate"
    assert exact["reporter_contact"] is None  # not until they claim it


def test_contact_visible_only_to_claiming_rescuer(api, reporter, rescuer, make_user, create_report):
    report = create_report(reporter)
    api.force_authenticate(rescuer)
    api.post(f"{URL}{report['id']}/claim/")
    data = api.get(f"{URL}{report['id']}/").data
    assert data["reporter_contact"]["phone"] == "+10000000001"

    other_rescuer = make_user(role="rescuer")
    api.force_authenticate(other_rescuer)
    assert api.get(f"{URL}{report['id']}/").data["reporter_contact"] is None


def test_public_user_serializer_hides_email(api, reporter, create_report):
    report = create_report(reporter)
    data = api.get(f"{URL}{report['id']}/").data
    assert "email" not in data["reporter"]


# ---------------------------------------------------------------- listing
def test_list_filters_and_nearby(api, reporter, create_report):
    create_report(reporter, latitude="14.599512", longitude="120.984222", urgency="critical")  # Manila
    create_report(reporter, latitude="14.676041", longitude="121.043700", urgency="low")       # QC ~10 km
    create_report(reporter, latitude="10.315699", longitude="123.885437", urgency="high")      # Cebu ~570 km

    assert api.get(URL).data["count"] == 3
    assert api.get(URL, {"urgency": "critical,high"}).data["count"] == 2
    assert api.get(URL, {"urgency": "nope"}).status_code == 400

    res = api.get(URL, {"near": "14.6,120.98", "radius_km": 20})
    assert res.data["count"] == 2
    distances = [r["distance_km"] for r in res.data["results"]]
    assert distances == sorted(distances) and distances[0] < 1

    res = api.get(URL, {"bbox": "123,10,124,11"})
    assert res.data["count"] == 1


# ---------------------------------------------------------------- claiming
def test_only_verified_rescuers_can_claim(api, reporter, create_report):
    report = create_report(reporter)
    api.force_authenticate(reporter)
    assert api.post(f"{URL}{report['id']}/claim/").status_code == 403


def test_second_claim_conflicts(api, reporter, rescuer, make_user, create_report):
    report = create_report(reporter)
    api.force_authenticate(rescuer)
    res = api.post(f"{URL}{report['id']}/claim/")
    assert res.status_code == 200 and res.data["status"] == "claimed"
    api.force_authenticate(make_user(role="rescuer"))
    assert api.post(f"{URL}{report['id']}/claim/").status_code == 409


def test_claim_limit(api, reporter, rescuer, create_report, settings):
    settings.MAX_ACTIVE_CLAIMS_PER_RESCUER = 1
    first, second = create_report(reporter), create_report(reporter)
    api.force_authenticate(rescuer)
    assert api.post(f"{URL}{first['id']}/claim/").status_code == 200
    assert api.post(f"{URL}{second['id']}/claim/").status_code == 400


def test_unclaim_returns_to_open(api, reporter, rescuer, make_user, create_report):
    report = create_report(reporter)
    api.force_authenticate(rescuer)
    api.post(f"{URL}{report['id']}/claim/")

    api.force_authenticate(make_user(role="rescuer"))
    assert api.post(f"{URL}{report['id']}/unclaim/").status_code == 403

    api.force_authenticate(rescuer)
    res = api.post(f"{URL}{report['id']}/unclaim/")
    assert res.data["status"] == "open" and res.data["claimed_by"] is None


# ---------------------------------------------------------------- status workflow
def test_full_rescue_flow(api, reporter, rescuer, create_report):
    report = create_report(reporter)
    rid = report["id"]
    api.force_authenticate(rescuer)
    api.post(f"{URL}{rid}/claim/")
    assert api.post(f"{URL}{rid}/status/", {"status": "en_route"}).data["status"] == "en_route"
    res = api.post(f"{URL}{rid}/status/", {"status": "rescued", "note": "Safe at the clinic."})
    assert res.data["status"] == "rescued" and res.data["rescued_at"]
    assert [u["status_to"] for u in res.data["updates"]] == ["open", "claimed", "en_route", "rescued"]
    assert api.post(f"{URL}{rid}/status/", {"status": "closed"}).data["status"] == "closed"


def test_invalid_transitions_and_strangers_blocked(api, reporter, rescuer, make_user, create_report):
    rid = create_report(reporter)["id"]
    api.force_authenticate(rescuer)
    # can't jump from open to rescued without claiming
    assert api.post(f"{URL}{rid}/status/", {"status": "rescued"}).status_code == 403
    api.post(f"{URL}{rid}/claim/")
    api.force_authenticate(make_user(role="rescuer"))
    assert api.post(f"{URL}{rid}/status/", {"status": "rescued"}).status_code == 403
    api.force_authenticate(reporter)
    assert api.post(f"{URL}{rid}/status/", {"status": "rescued"}).status_code == 403


def test_reporter_can_close_own_open_report(api, reporter, create_report):
    rid = create_report(reporter)["id"]
    api.force_authenticate(reporter)
    assert api.post(f"{URL}{rid}/status/", {"status": "closed", "note": "Owner found it."}).data["status"] == "closed"


def test_not_found_then_reopen_clears_claim(api, reporter, rescuer, create_report):
    rid = create_report(reporter)["id"]
    api.force_authenticate(rescuer)
    api.post(f"{URL}{rid}/claim/")
    api.post(f"{URL}{rid}/status/", {"status": "not_found"})
    res = api.post(f"{URL}{rid}/status/", {"status": "open"})
    assert res.data["status"] == "open" and res.data["claimed_by"] is None


# ---------------------------------------------------------------- editing
def test_edit_only_by_owner_while_open(api, reporter, rescuer, make_user, create_report):
    rid = create_report(reporter)["id"]
    api.force_authenticate(make_user())
    assert api.patch(f"{URL}{rid}/", {"urgency": "low"}).status_code == 403
    api.force_authenticate(reporter)
    assert api.patch(f"{URL}{rid}/", {"urgency": "critical"}).data["urgency"] == "critical"

    api.force_authenticate(rescuer)
    api.post(f"{URL}{rid}/claim/")
    api.force_authenticate(reporter)
    assert api.patch(f"{URL}{rid}/", {"urgency": "low"}).status_code == 403


def test_delete_is_soft(api, reporter, create_report):
    rid = create_report(reporter)["id"]
    api.force_authenticate(reporter)
    assert api.delete(f"{URL}{rid}/").status_code == 204
    assert api.get(f"{URL}{rid}/").status_code == 404
    assert DogReport.objects.filter(pk=rid, is_deleted=True).exists()


# ---------------------------------------------------------------- updates & photos
def test_updates_by_participants_only(api, reporter, rescuer, make_user, create_report, jpeg):
    rid = create_report(reporter)["id"]
    api.force_authenticate(make_user())
    assert api.post(f"{URL}{rid}/updates/", {"note": "hi"}).status_code == 403
    api.force_authenticate(reporter)
    res = api.post(f"{URL}{rid}/updates/", {"note": "Still here at 5pm", "photo": jpeg()}, format="multipart")
    assert res.status_code == 201 and res.data["photo"]


def test_photo_limit(api, reporter, create_report, jpeg, settings):
    rid = create_report(reporter)["id"]
    api.force_authenticate(reporter)
    res = api.post(f"{URL}{rid}/photos/", {"photos": [jpeg() for _ in range(4)]}, format="multipart")
    assert res.status_code == 201 and len(res.data["photos"]) == 5
    assert api.post(f"{URL}{rid}/photos/", {"photos": [jpeg()]}, format="multipart").status_code == 400


# ---------------------------------------------------------------- moderation
def test_flags_auto_hide(api, reporter, make_user, create_report, settings):
    settings.FLAG_AUTO_HIDE_THRESHOLD = 2
    rid = create_report(reporter)["id"]

    api.force_authenticate(reporter)
    assert api.post(f"{URL}{rid}/flag/", {"reason": "spam"}).status_code == 400  # own report

    flagger = make_user()
    api.force_authenticate(flagger)
    assert api.post(f"{URL}{rid}/flag/", {"reason": "spam"}).status_code == 201
    assert api.post(f"{URL}{rid}/flag/", {"reason": "spam"}).status_code == 400  # once per user
    api.force_authenticate(make_user())
    api.post(f"{URL}{rid}/flag/", {"reason": "fake"})

    api.force_authenticate(None)
    assert api.get(f"{URL}{rid}/").status_code == 404  # hidden from the public
    api.force_authenticate(reporter)
    assert api.get(f"{URL}{rid}/").status_code == 200  # owner still sees it


def test_mine_and_assigned(api, reporter, rescuer, create_report):
    rid = create_report(reporter)["id"]
    create_report(rescuer)
    api.force_authenticate(reporter)
    assert api.get(f"{URL}mine/").data["count"] == 1
    assert api.get(f"{URL}assigned/").status_code == 403
    api.force_authenticate(rescuer)
    api.post(f"{URL}{rid}/claim/")
    assert api.get(f"{URL}assigned/", {"active": "1"}).data["count"] == 1
