"""Photo files: checking and re-encoding an upload, and keeping the files on disk. No database here.

Every accepted photo is decoded and saved again as JPEG, whatever came in (JPEG, PNG or HEIC):
- browsers cannot show HEIC, which iPhones send;
- re-encoding drops the EXIF block — the phone model, the time and, above all, the GPS position;
- the real format is checked by decoding, not by the file name or the type the browser claims.

Layout under settings.upload_dir: photos/<key>.jpg, thumbs/<key>.jpg, and the same two folders
under archive/ for deleted photos.
"""

import uuid
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from backend.app.core.config import settings

register_heif_opener()

ACCEPTED_FORMATS = ("JPEG", "PNG", "HEIF")
# A few hundred kilobytes can unpack into gigabytes, so the size in pixels is checked before decoding.
# 25 megapixels take about 400 MB at worst.
MAX_PHOTO_MEGAPIXELS = 25
PHOTO_QUALITY = 85
THUMB_QUALITY = 75
_KINDS = ("photos", "thumbs")
ARCHIVE_DIR = "archive"


class InvalidPhoto(Exception):
    """The file is not a JPEG, PNG or HEIC image, or it is damaged."""


class PhotoTooLarge(Exception):
    """The file is bigger than settings.max_photo_mb."""


class PhotoTooManyPixels(Exception):
    """The picture is bigger than MAX_PHOTO_MEGAPIXELS."""


@dataclass(frozen=True)
class PreparedPhoto:
    """A checked photo, ready to save: the JPEG, its thumbnail and the photo's size in pixels."""

    data: bytes
    thumb: bytes
    width: int
    height: int


def max_photo_bytes() -> int:
    return settings.max_photo_mb * 1024 * 1024


def prepare_photo(raw: bytes) -> PreparedPhoto:
    """Check an uploaded file and turn it into a JPEG plus a thumbnail. CPU-bound: run it in a thread."""
    if len(raw) > max_photo_bytes():
        raise PhotoTooLarge(len(raw))
    try:
        # Only these decoders ever see the file; the others are never tried.
        with Image.open(BytesIO(raw), formats=ACCEPTED_FORMATS) as source:
            if source.format not in ACCEPTED_FORMATS:
                raise InvalidPhoto(source.format)
            # The size comes from the header: nothing is unpacked yet.
            if source.width * source.height > MAX_PHOTO_MEGAPIXELS * 1_000_000:
                raise PhotoTooManyPixels(f"{source.width}x{source.height}")
            source.load()
            icc_profile = source.info.get("icc_profile")
            # Phones store the photo sideways plus an "orientation" tag; turn the pixels instead.
            image = _to_rgb(ImageOps.exif_transpose(source))
    except Image.DecompressionBombError as exc:  # Pillow's own, much higher limit
        raise PhotoTooManyPixels(str(exc)) from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise InvalidPhoto(str(exc)) from exc

    image.thumbnail((settings.photo_max_side, settings.photo_max_side))
    thumb = image.copy()
    thumb.thumbnail((settings.photo_thumb_side, settings.photo_thumb_side))
    return PreparedPhoto(
        data=_jpeg(image, PHOTO_QUALITY, icc_profile),
        thumb=_jpeg(thumb, THUMB_QUALITY, icc_profile),
        width=image.width,
        height=image.height,
    )


def new_key() -> str:
    return uuid.uuid4().hex


def save_files(key: str, photo: PreparedPhoto) -> None:
    for kind, data in zip(_KINDS, (photo.data, photo.thumb), strict=True):
        path = file_path(key, kind)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def file_path(key: str, kind: str = "photos", *, archived: bool = False) -> Path:
    """Where a photo ("photos") or its thumbnail ("thumbs") lives."""
    base = Path(settings.upload_dir)
    if archived:
        base = base / ARCHIVE_DIR
    return base / kind / f"{key}.jpg"


def archive_files(key: str) -> None:
    """Move a deleted photo and its thumbnail to the archive; nothing is erased."""
    for kind in _KINDS:
        source = file_path(key, kind)
        if not source.exists():
            continue
        target = file_path(key, kind, archived=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        source.replace(target)


def remove_files(key: str) -> None:
    """Undo save_files for a photo that never made it into the database."""
    for kind in _KINDS:
        file_path(key, kind).unlink(missing_ok=True)


def _to_rgb(image: Image.Image) -> Image.Image:
    """JPEG has no transparency: put transparent pixels on white instead of the default black."""
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def _jpeg(image: Image.Image, quality: int, icc_profile: bytes | None) -> bytes:
    buffer = BytesIO()
    # No exif= argument: the saved file carries no EXIF. The colour profile stays (iPhones use Display P3).
    image.save(buffer, "JPEG", quality=quality, optimize=True, icc_profile=icc_profile)
    return buffer.getvalue()
