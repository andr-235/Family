from io import BytesIO
from json import dumps
from pathlib import Path
from tarfile import DIRTYPE, SYMTYPE, TarInfo
from tarfile import open as open_tar
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from scripts.family_backup import (
    BackupError,
    check_media,
    hashes,
    require_originals,
    restore,
    verify_backup,
)


class BackupGuardsTest(TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.original = self.folder / "db.dump"
        self.original.write_bytes(b"fixture")
        self.tar_path = self.folder / "media.tar"
        self.name = f"photos/{uuid4().hex}"

    def write_tar(self, *, extra: TarInfo | None = None) -> None:
        with open_tar(self.tar_path, "w") as archive:
            photos = TarInfo("photos")
            photos.type = DIRTYPE
            archive.addfile(photos)
            original = TarInfo(self.name)
            original.size = 3
            archive.addfile(original, BytesIO(b"raw"))
            if extra is not None:
                archive.addfile(extra, BytesIO(b"raw") if extra.size else None)

    def finish_manifest(self) -> None:
        (self.folder / "manifest.json").write_text(
            dumps({"version": 1, "sha256": hashes(self.folder)}),
            encoding="utf-8",
        )

    def test_completed_copy_hashes_both_parts(self) -> None:
        self.write_tar()
        self.finish_manifest()
        self.assertEqual(verify_backup(self.folder), {self.name: 3})
        self.original.write_bytes(b"bad")
        with self.assertRaises(BackupError):
            verify_backup(self.folder)

    def test_rejects_traversal_links_and_duplicate_names(self) -> None:
        shortcut = TarInfo(f"photos/{uuid4().hex}")
        shortcut.type = SYMTYPE
        shortcut.linkname = "/outside"
        duplicate = TarInfo(self.name)
        duplicate.size = 3
        for invalid in (TarInfo("../outside"), shortcut, duplicate):
            with self.subTest(path=invalid.name):
                self.write_tar(extra=invalid)
                with self.assertRaises(BackupError):
                    check_media(self.tar_path)

    def test_visible_original_requires_exact_size(self) -> None:
        key = self.name.removeprefix("photos/")
        for media in ({self.name: 3}, {}, {self.name: 2}):
            with (
                self.subTest(media=media),
                patch(
                    "scripts.family_backup.docker", side_effect=["f", f"{key}|3"]
                ) as docker,
            ):
                if media == {self.name: 3}:
                    require_originals("fixture-db", media)
                else:
                    with self.assertRaises(BackupError):
                        require_originals("fixture-db", media)
                self.assertNotIn(
                    "FROM chat_message_attachments", docker.call_args.args[-1]
                )

    def test_chat_original_requires_exact_size(self) -> None:
        key = self.name.removeprefix("photos/")
        with patch(
            "scripts.family_backup.docker", side_effect=["t", f"{key}|3"]
        ) as docker:
            with self.assertRaisesRegex(BackupError, "неполный оригинал"):
                require_originals("fixture-db", {})
            self.assertIn("FROM chat_message_attachments", docker.call_args.args[-1])

    def test_unknown_chat_schema_does_not_skip_the_check(self) -> None:
        with (
            patch("scripts.family_backup.docker", return_value="") as docker,
            self.assertRaisesRegex(BackupError, "таблиц чата"),
        ):
            require_originals("fixture-db", {})
        docker.assert_called_once()

    def test_never_touches_docker_for_invalid_or_missing_copy(self) -> None:
        self.write_tar()
        for target in ("family", f"family-restore-{uuid4().hex}"):
            with (
                self.subTest(target=target),
                patch("scripts.family_backup.docker") as docker,
                self.assertRaises(BackupError),
            ):
                restore(self.folder, self.folder / "fixture.env", target)
            docker.assert_not_called()
