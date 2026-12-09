from io import BytesIO
from pathlib import Path
from struct import error as StructError
from threading import BoundedSemaphore
from typing import BinaryIO

from PIL import Image, ImageOps

from app.infrastructure.photos.storage import MAX_PHOTO_PIXELS, InvalidPhotoError

_render_slots = BoundedSemaphore(2)


def render_jpeg(path: Path, max_edge: int = 800) -> bytes:
    with _render_slots, path.open("rb") as source:
        return _render_jpeg(source, max_edge, MAX_PHOTO_PIXELS)


def render_avatar(source: bytes) -> bytes:
    with _render_slots, BytesIO(source) as stream:
        return _render_jpeg(stream, 256, 16_000_000, formats=("JPEG", "PNG", "WEBP"))


def _render_jpeg(
    source: BinaryIO,
    max_edge: int,
    max_pixels: int,
    formats: tuple[str, ...] | None = None,
) -> bytes:
    try:
        with Image.open(source, formats=formats) as image:
            if image.width * image.height > max_pixels or getattr(
                image, "is_animated", False
            ):
                raise InvalidPhotoError
            image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
            ImageOps.exif_transpose(image, in_place=True)
            output = BytesIO()
            if "A" in image.getbands() or "transparency" in image.info:
                with (
                    image.convert("RGBA") as rgba,
                    Image.new("RGB", image.size, (247, 245, 250)) as rgb,
                ):
                    rgb.paste(rgba, mask=rgba.getchannel("A"))
                    rgb.save(output, format="JPEG", quality=82)
            else:
                with image.convert("RGB") as rgb:
                    rgb.save(output, format="JPEG", quality=82)
            return output.getvalue()
    except (
        OSError,
        ValueError,
        SyntaxError,
        StructError,
        Image.DecompressionBombError,
    ):
        raise InvalidPhotoError from None
