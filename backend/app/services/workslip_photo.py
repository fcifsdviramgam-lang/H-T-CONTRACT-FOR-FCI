"""Local OCR for workslip references only. No image or OCR text is retained."""

import re
import subprocess
from io import BytesIO
from threading import BoundedSemaphore

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_PHOTO_PIXELS = 20_000_000
OCR_SLOTS = BoundedSemaphore(1)
_REFERENCE = re.compile(
    r"(?<![A-Z0-9])WS[ \t\-–—]+([0-9](?:[ \t]*[0-9]){7})[ \t\-–—]+"
    r"([0-9](?:[ \t]*[0-9]){3,15})(?![A-Z0-9]|[ \t]+[0-9])"
)


class PhotoUnavailable(Exception):
    pass


def workslip_references(text: str) -> list[str]:
    refs = (f"WS-{''.join(day.split())}-{''.join(serial.split())}"
            for day, serial in _REFERENCE.findall(text.upper()))
    return list(dict.fromkeys(refs))[:12]


def scan_photo(payload: bytes) -> list[str]:
    if not payload or len(payload) > MAX_PHOTO_BYTES:
        raise ValueError("Choose a JPEG or PNG photo up to 5 MB.")
    if not OCR_SLOTS.acquire(blocking=False):
        raise PhotoUnavailable
    try:
        try:
            with Image.open(BytesIO(payload), formats=("JPEG", "PNG")) as source:
                if not 0 < source.width * source.height <= MAX_PHOTO_PIXELS or getattr(source, "is_animated", False):
                    raise ValueError("Use a single JPEG or PNG photo up to 20 megapixels.")
                # Shrink before creating any full-size orientation or grayscale copies.
                source.thumbnail((2200, 2200))
                photo = ImageOps.exif_transpose(source).convert("L")
                normalized = BytesIO()
                photo.save(normalized, format="PNG")
        except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
            raise ValueError("The photo could not be opened. Use a valid JPEG or PNG.") from exc
        try:
            result = subprocess.run(
                ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "11"],
                input=normalized.getvalue(), capture_output=True, check=True, timeout=8,
                env={"PATH": "/usr/bin:/bin", "OMP_THREAD_LIMIT": "1"},
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise PhotoUnavailable from exc
        return workslip_references(result.stdout.decode("utf-8", errors="replace"))
    finally:
        OCR_SLOTS.release()
