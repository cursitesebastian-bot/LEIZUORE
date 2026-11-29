"""Validate, normalise and resize uploaded images (runs in a worker thread)."""

import io

from PIL import Image, ImageOps, UnidentifiedImageError

from app.errors import bad_request

MAX_BYTES = 5 * 1024 * 1024
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
Image.MAX_IMAGE_PIXELS = 40_000_000  # decompression-bomb guard

# kind -> target size. Cover is cropped to the 16:10 event-card ratio.
COVER_SIZE = (1600, 1000)
LOGO_SIZE = (512, 512)
GALLERY_MAX = 1600
DOCUMENT_MAX = 2400


def process_image(data: bytes, kind: str) -> bytes:
    if len(data) > MAX_BYTES:
        raise bad_request("image_too_large", "That image is over 5 MB. Please choose a smaller one.")
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in ALLOWED_FORMATS:
            raise bad_request("image_type", "Please upload a JPG, PNG or WebP image.")
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise bad_request("image_invalid", "We could not read that file as an image. Try a different one.") from None

    img = ImageOps.exif_transpose(img)  # honour phone camera rotation
    img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")

    if kind == "cover":
        img = ImageOps.fit(img, COVER_SIZE, Image.Resampling.LANCZOS)
    elif kind == "logo":
        img = ImageOps.fit(img, LOGO_SIZE, Image.Resampling.LANCZOS)
    else:
        limit = DOCUMENT_MAX if kind == "document" else GALLERY_MAX
        img.thumbnail((limit, limit), Image.Resampling.LANCZOS)

    out = io.BytesIO()
    img.save(out, format="WEBP", quality=82, method=4)  # re-encoding also strips EXIF/GPS
    return out.getvalue()
