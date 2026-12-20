"""Validate, preview and prepare actual supported image formats before API calls."""
import base64
import io
import warnings
from PIL import Image, ImageOps
from config import IMAGE_JPEG_QUALITY, IMAGE_MAX_SIZE

MAX_BYTES = 12 * 1024 * 1024
MAX_PIXELS = 25_000_000
MIN_SIDE = 128


def validate_image(image_bytes: bytes) -> tuple[str, bytes]:
    """Return (safe user-facing error, normalized preview JPEG). Does not claim to assess blur."""
    if not image_bytes or len(image_bytes) > MAX_BYTES:
        return "Upload a non-empty image of 12 MB or less.", b""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(image_bytes)) as original:
                if original.format not in {"JPEG", "PNG", "WEBP"} or getattr(original, "is_animated", False):
                    return "Use a still JPG, PNG or WEBP photo.", b""
                if min(original.size) < MIN_SIDE:
                    return "Image is too small. Use at least 128 × 128 pixels.", b""
                if original.width * original.height > MAX_PIXELS:
                    return "Image is too large in resolution. Use a photo under 25 megapixels.", b""
                original.load()
                img = ImageOps.exif_transpose(original).convert("RGB")
                img.thumbnail((960, 960))
                buffer = io.BytesIO()
                img.save(buffer, format="JPEG", quality=85)
                return "", buffer.getvalue()
    except Exception:
        return "Could not read this photo. Upload a valid JPG, PNG or WEBP image.", b""


def image_bytes_to_base64(image_bytes: bytes) -> tuple[str, str]:
    error, preview = validate_image(image_bytes)
    if error:
        return "", error
    try:
        with Image.open(io.BytesIO(preview)) as image:
            image.thumbnail(IMAGE_MAX_SIZE)
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=IMAGE_JPEG_QUALITY, optimize=True)
        return base64.b64encode(buffer.getvalue()).decode("utf-8"), ""
    except Exception:
        return "", "Could not prepare this photo."
