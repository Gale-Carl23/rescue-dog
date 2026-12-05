"""Production configuration: Vercel Blob media storage and how settings resolve on Vercel."""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from django.core.files.base import ContentFile

from config import storage

BACKEND = Path(__file__).resolve().parent.parent
FAKE_TOKEN = "vercel_blob_rw_AbC123xyz_notarealsecret"


# ---------------------------------------------------------------- blob storage
def test_store_id_and_origin_from_token(monkeypatch):
    monkeypatch.delenv("BLOB_STORE_ID", raising=False)
    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", FAKE_TOKEN)
    assert storage.blob_store_id() == "AbC123xyz"
    assert storage.blob_public_origin() == "https://abc123xyz.public.blob.vercel-storage.com"


def test_store_id_env_wins(monkeypatch):
    monkeypatch.setenv("BLOB_STORE_ID", "store_Zz9")
    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", FAKE_TOKEN)
    assert storage.blob_store_id() == "Zz9"


def test_no_blob_configured(monkeypatch):
    monkeypatch.delenv("BLOB_STORE_ID", raising=False)
    monkeypatch.delenv("BLOB_READ_WRITE_TOKEN", raising=False)
    assert storage.blob_public_origin() == ""


class FakeBlob:
    def __init__(self):
        self.calls = []

    def put_blob(self, pathname, body, **kwargs):
        self.calls.append(("put", pathname, body, kwargs))
        return SimpleNamespace(pathname=pathname, url=f"https://x.public.blob.vercel-storage.com/{pathname}")

    def delete_blob(self, target):
        self.calls.append(("delete", target))


def test_save_uploads_public_with_long_cache_and_returns_path(monkeypatch):
    fake = FakeBlob()
    monkeypatch.setattr(storage.VercelBlobStorage, "_client", staticmethod(lambda: fake))
    store = storage.VercelBlobStorage(base_url="https://abc.public.blob.vercel-storage.com/")
    name = store.save("reports/1f2e.jpg", ContentFile(b"jpeg-bytes"))
    assert name == "reports/1f2e.jpg"
    op, path, body, kwargs = fake.calls[0]
    assert (op, path, body) == ("put", "reports/1f2e.jpg", b"jpeg-bytes")
    assert kwargs["access"] == "public"
    assert kwargs["content_type"] == "image/jpeg"
    assert kwargs["cache_control_max_age"] == storage.ONE_YEAR
    assert store.url(name) == "https://abc.public.blob.vercel-storage.com/reports/1f2e.jpg"
    store.delete(name)
    assert fake.calls[-1] == ("delete", "reports/1f2e.jpg")


# ---------------------------------------------------------------- settings on Vercel
def resolve_settings(**env):
    """Import the real settings module in a fresh process with the given environment."""
    script = (
        "import json, django; from django.conf import settings; django.setup();"
        "db = settings.DATABASES['default'];"
        "print(json.dumps({"
        "'hosts': settings.ALLOWED_HOSTS, 'csrf': settings.CSRF_TRUSTED_ORIGINS,"
        "'frontend': settings.FRONTEND_URL, 'media': settings.STORAGES['default']['BACKEND'],"
        "'static': settings.STORAGES['staticfiles']['BACKEND'], 'finders': settings.WHITENOISE_USE_FINDERS,"
        "'cache': settings.CACHES['default']['BACKEND'], 'proxies': settings.TRUSTED_PROXY_COUNT,"
        "'conn_age': db.get('CONN_MAX_AGE'), 'no_cursors': db.get('DISABLE_SERVER_SIDE_CURSORS', False),"
        "'ssl': db.get('OPTIONS', {}).get('sslmode'), 'img_src': settings.SECURE_CSP['img-src'],"
        "'ssl_redirect': settings.SECURE_SSL_REDIRECT}))"
    )
    keep = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP")}
    full_env = {
        **keep,
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "SECRET_KEY": "x" * 60,
        "PYTHONIOENCODING": "utf-8",
        "READ_DOT_ENV": "0",
        **env,
    }
    out = subprocess.run(  # noqa: S603 - fixed interpreter and script
        [sys.executable, "-c", script], cwd=BACKEND, env=full_env, capture_output=True, text=True, check=True
    )
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_settings_on_vercel_with_supabase_pooler_and_blob():
    s = resolve_settings(
        DEBUG="False",
        VERCEL="1",
        VERCEL_PROJECT_PRODUCTION_URL="rescue-dog.vercel.app",
        VERCEL_URL="rescue-dog-abc123.vercel.app",
        ALLOWED_HOSTS="localhost",
        DATABASE_URL="postgres://app.ref:pw@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres",
        BLOB_READ_WRITE_TOKEN=FAKE_TOKEN,
    )
    assert s["hosts"] == ["localhost", "rescue-dog.vercel.app", "rescue-dog-abc123.vercel.app"]
    assert s["csrf"] == ["https://rescue-dog.vercel.app", "https://rescue-dog-abc123.vercel.app"]
    assert s["frontend"] == "https://rescue-dog.vercel.app"
    assert s["media"] == "config.storage.VercelBlobStorage"
    assert s["static"].endswith("StaticFilesStorage") and "Manifest" not in s["static"] and s["finders"]
    assert s["cache"].endswith("DatabaseCache")
    assert s["proxies"] == 1
    assert s["conn_age"] == 0 and s["no_cursors"] is True and s["ssl"] == "require"
    assert "https://abc123xyz.public.blob.vercel-storage.com" in s["img_src"]
    assert s["ssl_redirect"] is True


def test_settings_off_vercel_are_unchanged():
    s = resolve_settings(
        DEBUG="False",
        ALLOWED_HOSTS="api.example.com",
        FRONTEND_URL="https://rescuedog.example.com",
        DATABASE_URL="postgres://u:pw@db.example.com:5432/rescuedog",
    )
    assert s["hosts"] == ["api.example.com"]
    assert s["media"].endswith("FileSystemStorage")
    assert "Manifest" in s["static"] and not s["finders"]
    assert s["cache"].endswith("LocMemCache")
    assert s["proxies"] == 0
    assert s["conn_age"] == 60 and s["no_cursors"] is False
