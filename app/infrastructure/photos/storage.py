from dataclasses import dataclass
from hashlib import file_digest
from os import SEEK_END
from struct import error as StructError
from typing import BinaryIO
from uuid import UUID, uuid4

from PIL import Image
from pillow_heif import register_heif_opener

from app.infrastructure.media_storage import MediaStorage

MAX_PHOTO_BYTES = 20_000_000
MAX_PHOTO_PIXELS = 50_000_000
IMAGE_TYPES = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "HEIF": "image/heif",
}

register_heif_opener(
    thumbnails=False, depth_images=False, aux_images=False, decode_threads=1
)


class PhotoTooLargeError(Exception):
    pass


class InvalidPhotoError(Exception):
    pass


@dataclass(frozen=True)
class StoredPhoto:
    key: UUID
    content_type: str
    size_bytes: int
    sha256: str


def save_photo(storage: MediaStorage, file: BinaryIO) -> StoredPhoto:
    size = file.seek(0, SEEK_END)
    if size > MAX_PHOTO_BYTES:
        raise PhotoTooLargeError
    file.seek(0)
    try:
        with Image.open(file, formats=list(IMAGE_TYPES)) as image:
            if image.width * image.height > MAX_PHOTO_PIXELS or getattr(
                image, "is_animated", False
            ):
                raise InvalidPhotoError
            content_type = IMAGE_TYPES.get(image.format or "")
            if image.format == "HEIF":
                content_type = getattr(image, "custom_mimetype", None)
                if content_type not in {"image/heic", "image/heif"}:
                    raise InvalidPhotoError
            image.verify()
        with Image.open(file, formats=list(IMAGE_TYPES)) as image:
            image.load()
    except (
        OSError,
        ValueError,
        SyntaxError,
        StructError,
        Image.DecompressionBombError,
    ):
        raise InvalidPhotoError from None
    if content_type is None:
        raise InvalidPhotoError

    key = uuid4()
    file.seek(0)
    digest = file_digest(file, "sha256").hexdigest()
    file.seek(0)
    storage.save(key, file)
    return StoredPhoto(key, content_type, size, digest)


def photo_fingerprints(
    storage: MediaStorage, photos: dict[UUID, UUID]
) -> dict[UUID, str]:
    result = {}
    for photo_id, key in photos.items():
        try:
            with storage.open(key) as file:
                result[photo_id] = file_digest(file, "sha256").hexdigest()
        except FileNotFoundError:
            # A photo can disappear while a post is being edited.
            continue
    return result
