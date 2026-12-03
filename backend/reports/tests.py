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
    create_report(reporter, latitude="14.676041", longitude="121.043700", urgency="low")  # QC ~10 km
    create_report(reporter, latitude="10.315699", longitude="123.885437", urgency="high")  # Cebu ~570 km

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
def test_full_rescue_flow(api, reporter, rescuer, moderator, create_report, jpeg):
    rid = create_report(reporter)["id"]
    api.force_authenticate(rescuer)
    api.post(f"{URL}{rid}/claim/")
    assert api.post(f"{URL}{rid}/status/", {"status": "en_route"}).data["status"] == "en_route"

    # The rescuer reports the rescue with a photo; it waits for an admin.
    res = api.post(f"{URL}{rid}/report-rescue/", {"photo": jpeg(), "note": "Safe at the clinic."}, format="multipart")
    assert res.status_code == 200, res.data
    assert res.data["status"] == "rescue_pending" and res.data["rescued_at"] is None
    assert res.data["rescue_proof"]["photo"] and res.data["rescue_proof"]["note"] == "Safe at the clinic."
    assert not res.data["permissions"]["can_report_rescue"]

    # The admin checks the photo and confirms.
    api.force_authenticate(moderator)
    detail = api.get(f"{URL}{rid}/").data
    assert detail["permissions"]["can_review_rescue"]
    res = api.post(f"{URL}{rid}/confirm-rescue/", {})
    assert res.status_code == 200, res.data
    assert res.data["status"] == "rescued" and res.data["rescued_at"]
    assert [u["status_to"] for u in res.data["updates"]] == ["open", "claimed", "en_route", "rescue_pending", "rescued"]
    assert DogReport.objects.get(pk=rid).rescue_verified_by == moderator

    api.force_authenticate(rescuer)
    assert api.post(f"{URL}{rid}/status/", {"status": "closed"}).data["status"] == "closed"


def test_invalid_transitions_and_strangers_blocked(api, reporter, rescuer, make_user, create_report):
    rid = create_report(reporter)["id"]
    api.force_authenticate(rescuer)
    # can't jump from open to rescued without claiming
    assert api.post(f"{URL}{rid}/status/", {"status": "rescued"}).status_code == 403
    api.post(f"{URL}{rid}/claim/")
    # the handling rescuer can't mark it rescued either: they must send proof for an admin to check
    res = api.post(f"{URL}{rid}/status/", {"status": "rescued"})
    assert res.status_code == 403 and "photo" in res.data["detail"]
    # rescue_pending is only reachable through report-rescue
    assert api.post(f"{URL}{rid}/status/", {"status": "rescue_pending"}).status_code == 403
    api.force_authenticate(make_user(role="rescuer"))
    assert api.post(f"{URL}{rid}/status/", {"status": "rescued"}).status_code == 403
    api.force_authenticate(reporter)
    assert api.post(f"{URL}{rid}/status/", {"status": "rescued"}).status_code == 403


# ---------------------------------------------------------------- rescue checks
def _claimed(api, reporter, rescuer, create_report):
    rid = create_report(reporter)["id"]
    api.force_authenticate(rescuer)
    api.post(f"{URL}{rid}/claim/")
    return rid


def test_report_rescue_needs_a_valid_photo(api, reporter, rescuer, create_report):
    rid = _claimed(api, reporter, rescuer, create_report)
    assert api.post(f"{URL}{rid}/report-rescue/", {"note": "Got him"}, format="multipart").status_code == 400
    fake = SimpleUploadedFile("dog.jpg", b"not an image", content_type="image/jpeg")
    assert api.post(f"{URL}{rid}/report-rescue/", {"photo": fake}, format="multipart").status_code == 400
    assert DogReport.objects.get(pk=rid).status == "claimed"


def test_only_the_handling_rescuer_can_report_rescue(api, reporter, rescuer, make_user, create_report, jpeg):
    rid = create_report(reporter)["id"]
    api.force_authenticate(rescuer)
    # not claimed yet
    assert api.post(f"{URL}{rid}/report-rescue/", {"photo": jpeg()}, format="multipart").status_code == 403
    api.post(f"{URL}{rid}/claim/")
    for other in (make_user(role="rescuer"), reporter):
        api.force_authenticate(other)
        assert api.post(f"{URL}{rid}/report-rescue/", {"photo": jpeg()}, format="multipart").status_code == 403
    assert DogReport.objects.get(pk=rid).status == "claimed"


def test_pending_rescue_cannot_be_reported_twice_or_released(api, reporter, rescuer, create_report, jpeg):
    rid = _claimed(api, reporter, rescuer, create_report)
    assert api.post(f"{URL}{rid}/report-rescue/", {"photo": jpeg()}, format="multipart").status_code == 200
    assert api.post(f"{URL}{rid}/report-rescue/", {"photo": jpeg()}, format="multipart").status_code == 400
    assert api.post(f"{URL}{rid}/unclaim/").status_code == 400
    # still in the rescuer's list while it waits
    assert [r["id"] for r in api.get(f"{URL}assigned/?active=1").data["results"]] == [rid]


def test_only_admins_confirm_or_reject(api, reporter, rescuer, create_report, jpeg):
    rid = _claimed(api, reporter, rescuer, create_report)
    api.post(f"{URL}{rid}/report-rescue/", {"photo": jpeg()}, format="multipart")
    for user in (rescuer, reporter):
        api.force_authenticate(user)
        assert api.post(f"{URL}{rid}/confirm-rescue/", {}).status_code == 403
        assert api.post(f"{URL}{rid}/reject-rescue/", {"reason": "x"}).status_code == 403
        assert api.get(f"{URL}rescue-reviews/").status_code == 403
    assert DogReport.objects.get(pk=rid).status == "rescue_pending"


def test_admin_rejects_proof_and_rescuer_tries_again(api, reporter, rescuer, moderator, create_report, jpeg):
    rid = _claimed(api, reporter, rescuer, create_report)
    api.post(f"{URL}{rid}/report-rescue/", {"photo": jpeg()}, format="multipart")

    api.force_authenticate(moderator)
    assert api.post(f"{URL}{rid}/reject-rescue/", {"reason": ""}).status_code == 400
    res = api.post(f"{URL}{rid}/reject-rescue/", {"reason": "Photo is too dark."})
    assert res.status_code == 200
    assert res.data["status"] == "claimed" and res.data["claimed_by"]["id"] == rescuer.id
    assert res.data["updates"][-1]["note"] == "Rescue proof not accepted: Photo is too dark."
    # nothing left to confirm
    assert api.post(f"{URL}{rid}/confirm-rescue/", {}).status_code == 400

    api.force_authenticate(rescuer)
    res = api.post(f"{URL}{rid}/report-rescue/", {"photo": jpeg()}, format="multipart")
    assert res.data["status"] == "rescue_pending"


def test_review_queue_lists_only_pending_rescues(api, reporter, rescuer, moderator, create_report, jpeg):
    pending = _claimed(api, reporter, rescuer, create_report)
    api.post(f"{URL}{pending}/report-rescue/", {"photo": jpeg()}, format="multipart")
    _claimed(api, reporter, rescuer, create_report)  # claimed, no proof yet

    api.force_authenticate(moderator)
    res = api.get(f"{URL}rescue-reviews/")
    assert res.status_code == 200
    assert [r["id"] for r in res.data["results"]] == [pending]
    assert res.data["results"][0]["rescue_proof"]["photo"]


def test_confirmed_rescue_leaves_the_map(api, reporter, rescuer, moderator, create_report, jpeg):
    rid = _claimed(api, reporter, rescuer, create_report)
    map_filter = f"{URL}?status=open,claimed,en_route,rescue_pending"
    api.post(f"{URL}{rid}/report-rescue/", {"photo": jpeg()}, format="multipart")
    api.force_authenticate(None)
    assert rid in [r["id"] for r in api.get(map_filter).data["results"]]  # still shown while it's checked

    api.force_authenticate(moderator)
    api.post(f"{URL}{rid}/confirm-rescue/", {})
    api.force_authenticate(None)
    assert rid not in [r["id"] for r in api.get(map_filter).data["results"]]


def test_admin_actions_confirm_and_reject(admin_client, reporter, rescuer, moderator, api, create_report, jpeg):
    from reports.admin import ADMIN_REJECT_REASON

    first = _claimed(api, reporter, rescuer, create_report)
    second = _claimed(api, reporter, rescuer, create_report)
    for rid in (first, second):
        api.post(f"{URL}{rid}/report-rescue/", {"photo": jpeg()}, format="multipart")

    changelist = "/admin/reports/dogreport/"
    page = admin_client.get(f"{changelist}{first}/change/")
    assert b'alt="Rescue proof"' in page.content  # the proof image itself, not just the label

    admin_client.post(changelist, {"action": "confirm_rescue", "_selected_action": [first]})
    admin_client.post(changelist, {"action": "reject_rescue", "_selected_action": [second]})
    assert DogReport.objects.get(pk=first).status == "rescued"
    second_report = DogReport.objects.get(pk=second)
    assert second_report.status == "claimed"
    assert second_report.updates.last().note.endswith(ADMIN_REJECT_REASON)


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
