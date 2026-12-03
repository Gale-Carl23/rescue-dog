"""API contract checks: the OpenAPI schema is valid and matches what the endpoints return."""

import pytest
import yaml
from django.core.management import call_command

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def schema(django_db_blocker, tmp_path_factory):
    out = tmp_path_factory.mktemp("schema") / "openapi.yaml"
    with django_db_blocker.unblock():
        # --validate checks it against the OpenAPI 3 spec; --fail-on-warn fails on any
        # endpoint the generator couldn't describe.
        call_command("spectacular", "--validate", "--fail-on-warn", "--file", str(out))
    return yaml.safe_load(out.read_text())


EXPECTED_PATHS = {
    "/api/v1/auth/register/": {"post"},
    "/api/v1/auth/token/": {"post"},
    "/api/v1/auth/token/refresh/": {"post"},
    "/api/v1/auth/logout/": {"post"},
    "/api/v1/auth/me/": {"get", "patch"},
    "/api/v1/auth/verify-email/": {"post"},
    "/api/v1/auth/verify-email/resend/": {"post"},
    "/api/v1/auth/password-reset/": {"post"},
    "/api/v1/auth/password-reset/confirm/": {"post"},
    "/api/v1/auth/rescuer-applications/": {"get", "post"},
    "/api/v1/reports/": {"get", "post"},
    "/api/v1/reports/{id}/": {"get", "patch", "delete"},
    "/api/v1/reports/{id}/claim/": {"post"},
    "/api/v1/reports/{id}/unclaim/": {"post"},
    "/api/v1/reports/{id}/status/": {"post"},
    "/api/v1/reports/{id}/updates/": {"get", "post"},
    "/api/v1/reports/{id}/photos/": {"post"},
    "/api/v1/reports/{id}/flag/": {"post"},
    "/api/v1/reports/{id}/report-rescue/": {"post"},
    "/api/v1/reports/{id}/confirm-rescue/": {"post"},
    "/api/v1/reports/{id}/reject-rescue/": {"post"},
    "/api/v1/reports/rescue-reviews/": {"get"},
    "/api/v1/reports/mine/": {"get"},
    "/api/v1/reports/assigned/": {"get"},
}


def test_schema_documents_every_endpoint(schema):
    for path, methods in EXPECTED_PATHS.items():
        assert path in schema["paths"], f"{path} missing from the OpenAPI schema"
        assert methods <= set(schema["paths"][path]), f"{path}: expected {methods}"


def test_no_undocumented_or_unexpected_endpoints(schema):
    assert set(schema["paths"]) == set(EXPECTED_PATHS), "An endpoint was added or removed: update EXPECTED_PATHS"


def test_put_is_not_exposed(schema):
    # Full replacement (PUT) would let clients overwrite fields they shouldn't; only PATCH is allowed.
    for path, ops in schema["paths"].items():
        assert "put" not in ops, path


def test_detail_response_matches_schema_fields(api, reporter, create_report, schema):
    report = create_report(reporter)
    data = api.get(f"/api/v1/reports/{report['id']}/").json()
    documented = set(schema["components"]["schemas"]["DogReportDetail"]["properties"])
    # Fields the serializer adds at runtime (privacy flags, permissions) are allowed on top.
    runtime_extras = {"location_is_approximate", "distance_km", "reporter_contact", "permissions"}
    assert set(data) - runtime_extras == documented


def test_docs_page_is_served(client):
    res = client.get("/api/docs/")
    assert res.status_code == 200
    assert b"<script" in res.content and b"cdn.jsdelivr" not in res.content  # self-hosted assets only
