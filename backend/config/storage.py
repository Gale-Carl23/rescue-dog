"""Media storage on Vercel Blob, for deployments where the server's own disk doesn't last.

Serverless functions lose any file written to disk, so uploaded photos go to a public Blob
store instead. Photos are already re-encoded with random names (reports/images.py), so the
stored path is used as-is and nothing is ever overwritten.

Credentials come from the environment: BLOB_READ_WRITE_TOKEN (set by Vercel when a Blob store
is connected to the project), or BLOB_STORE_ID together with Vercel's OIDC token.
"""

import mimetypes
import os
from urllib.parse import quote

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible

DELIVERY_SUFFIX = ".public.blob.vercel-storage.com"
ONE_YEAR = 60 * 60 * 24 * 365


def blob_store_id() -> str:
    """The store id, from BLOB_STORE_ID or from the read-write token (vercel_blob_rw_<store>_<secret>)."""
    store = os.environ.get("BLOB_STORE_ID", "").strip().removeprefix("store_")
    if store:
        return store
    token = (os.environ.get("BLOB_READ_WRITE_TOKEN") or "").strip()
    prefix = "vercel_blob_rw_"
    if token.startswith(prefix):
        store, _, _secret = token[len(prefix) :].partition("_")
        return store
    return ""


def blob_public_origin() -> str:
    store = blob_store_id()
    return f"https://{store.lower()}{DELIVERY_SUFFIX}" if store else ""


@deconstructible
class VercelBlobStorage(Storage):
    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or blob_public_origin()).rstrip("/")

    @staticmethod
    def _client():
        from vercel.blob import sync  # imported lazily: only deployments on Vercel need the SDK

        return sync

    def _save(self, name, content):
        content.seek(0)
        data = content.read()
        result = self._client().put_blob(
            name,
            data,
            access="public",
            content_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
            cache_control_max_age=ONE_YEAR,  # names are random, so a cached copy never goes stale
        )
        return result.pathname

    def _open(self, name, mode="rb"):
        return ContentFile(self._client().get_blob(name, access="public").body, name=name)

    def exists(self, name):
        # Every name is a fresh random one, and put_blob refuses to overwrite, so no lookup is needed.
        return False

    def delete(self, name):
        if name:
            self._client().delete_blob(name)

    def size(self, name):
        return self._client().head_blob(name).size

    def url(self, name):
        return f"{self.base_url}/{quote(name)}"
