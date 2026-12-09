from dataclasses import dataclass
from json import dumps
from pathlib import Path
from typing import BinaryIO
from zipfile import ZIP_STORED, ZipFile

from app.infrastructure.photo_zip import copy_original


@dataclass(frozen=True)
class ArchiveEntry:
    name: str
    path: Path
    size: int


def write_family_zip(
    output: BinaryIO,
    entries: list[ArchiveEntry],
    manifest: dict[str, object] | None = None,
) -> int:
    with ZipFile(output, mode="w", compression=ZIP_STORED) as archive:
        if manifest is not None:
            archive.writestr(
                "manifest.json", dumps(manifest, ensure_ascii=False, indent=2) + "\n"
            )
        for entry in entries:
            copy_original(archive, entry.name, entry.path, entry.size)
    size = output.tell()
    output.seek(0)
    return size
