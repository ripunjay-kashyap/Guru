import io

from PIL import Image as Pillow
from PIL import ImageOps, UnidentifiedImageError

from app.errors import AppError

MAX_SIDE = 2000
ACCEPTED = ("JPEG", "PNG", "WEBP")

Pillow.MAX_IMAGE_PIXELS = 60_000_000


def normalise(raw: bytes) -> bytes:
    """Validates an upload and re-encodes it: upright, a sensible size, and with no location or camera data."""
    try:
        with Pillow.open(io.BytesIO(raw), formats=ACCEPTED) as source:
            upright = ImageOps.exif_transpose(source)
            upright.thumbnail((MAX_SIDE, MAX_SIDE))
            if upright.mode != "RGB":
                canvas = Pillow.new("RGB", upright.size, "white")
                rgba = upright.convert("RGBA")
                canvas.paste(rgba, mask=rgba.getchannel("A"))
                upright = canvas
            output = io.BytesIO()
            upright.save(output, "JPEG", quality=88, optimize=True)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Pillow.DecompressionBombError) as exc:
        raise AppError(422, "bad_image", "That file could not be opened. Use a JPG, PNG or WebP photo.") from exc
