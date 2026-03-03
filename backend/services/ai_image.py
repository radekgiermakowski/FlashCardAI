"""
AI image generation service — compression utility.

This module provides image compression for base64 data URLs
received from the frontend (Puter.js / FLUX.1 image generation).

The frontend generates images via Puter.js, and this module
compresses them to JPEG before storing in the database.
"""

import base64
import io
import logging

from PIL import Image

logger = logging.getLogger(__name__)

# JPEG quality for compression (0-100, lower = smaller file)
_JPEG_QUALITY = 75

# Max image dimensions (resize to save DB space)
_MAX_SIZE = (512, 512)


def compress_image_data_url(data_url: str) -> str:
    """
    Compress a base64 data URL image to a JPEG data URL.

    Takes the raw data URL from Puter.js image generation,
    resizes it if too large, converts to JPEG, and returns
    a compressed data URL for DB storage.

    Args:
        data_url: Full data URL string (data:image/...;base64,...).

    Returns:
        Compressed JPEG data URL (data:image/jpeg;base64,...).
        Returns the original if compression fails.
    """
    try:
        # Extract base64 data from the data URL
        if ";base64," not in data_url:
            logger.warning("Not a valid data URL, returning as-is")
            return data_url

        raw_b64 = data_url.split(";base64,", 1)[1]
        raw_bytes = base64.b64decode(raw_b64)

        # Open the image with Pillow
        img = Image.open(io.BytesIO(raw_bytes))

        # Resize if too large (preserves aspect ratio)
        img.thumbnail(_MAX_SIZE, Image.LANCZOS)

        # Ensure RGB mode (JPEG doesn't support alpha)
        if img.mode != "RGB":
            img = img.convert("RGB")

        # Compress to JPEG
        buffer = io.BytesIO()
        img.save(
            buffer, format="JPEG",
            quality=_JPEG_QUALITY, optimize=True,
        )
        jpeg_bytes = buffer.getvalue()
        buffer.close()

        # Encode as base64 data URL
        b64 = base64.b64encode(jpeg_bytes).decode("ascii")
        size_kb = len(jpeg_bytes) / 1024

        logger.info(
            "Image compressed: %dx%d, %.1f KB JPEG",
            img.width, img.height, size_kb,
        )

        return f"data:image/jpeg;base64,{b64}"

    except Exception as exc:
        logger.error("Image compression failed: %s", exc)
        return data_url


async def generate_image(phrase: str) -> str:
    """
    Stub for backward compatibility.

    Image generation is now handled by Puter.js in the frontend.
    This function is kept as a no-op fallback.

    Args:
        phrase: The English phrase (unused).

    Returns:
        Empty string — images come from the frontend.
    """
    logger.info(
        "generate_image called for '%s' — "
        "image gen is now frontend-only via Puter.js",
        phrase,
    )
    return ""
