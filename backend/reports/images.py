"""Safe handling of uploaded photos.

Every upload is opened with Pillow (the extension and Content-Type are not trusted),
size-checked, rotated upright, and re-encoded as a fresh JPEG. Re-encoding drops all
metadata, including EXIF GPS coordinates that could reveal where a reporter lives,
and neutralizes files crafted to look like images.
"""

import io
import uuid
import warnings

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 40_000_000  # ~ 7300 x 5500; anything larger is rejected
MAIN_MAX_SIDE = 1600
THUMB_MAX_SIDE = 400


def _encode(img: Image.Image, max_side: int) -> ContentFile:
    copy = img.copy()
    copy.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    copy.save(buffer, format="JPEG", quality=85, optimize=True)  # no exif= → metadata dropped
    return ContentFile(buffer.getvalue(), name=f"{uuid.uuid4().hex}.jpg")


def process_photo(upload) -> tuple[ContentFile, ContentFile]:
    """Validate an uploaded file and return (full_image, thumbnail) as clean JPEGs."""
    if upload.size > settings.MAX_PHOTO_BYTES:
        raise ValidationError(f"Each photo must be {settings.MAX_PHOTO_BYTES // (1024 * 1024)} MB or smaller.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            upload.seek(0)
            probe = Image.open(upload)
            if probe.format not in ALLOWED_FORMATS:
                raise ValidationError("Photos must be JPEG, PNG or WebP.")
            if probe.width * probe.height > MAX_PIXELS:
                raise ValidationError("Photo dimensions are too large.")
            probe.verify()  # structural check; the object is unusable afterwards

            upload.seek(0)
            img = Image.open(upload)
            img.load()
    except ValidationError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, SyntaxError):
        raise ValidationError("That file is not a valid image.") from None

    img = ImageOps.exif_transpose(img)  # apply camera rotation before metadata is dropped
    if img.mode not in ("RGB", "L"):
        background = Image.new("RGB", img.size, (255, 255, 255))
        rgba = img.convert("RGBA")
        background.paste(rgba, mask=rgba.split()[-1])
        img = background
    elif img.mode == "L":
        img = img.convert("RGB")

    return _encode(img, MAIN_MAX_SIDE), _encode(img, THUMB_MAX_SIDE)
