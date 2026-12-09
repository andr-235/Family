import json
from io import BytesIO
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app.infrastructure.photo_storage import PhotoStorage
from app.infrastructure.video_storage import (
    InvalidVideoError,
    VideoTooLargeError,
    VideoTooLongError,
    save_video,
)

MP4_HEADER = b"\0\0\0\x14ftypisom\0\0\0\0mp42"
WEBM_HEADER = bytes.fromhex("1A45DFA3 87 4282 84") + b"webm"


class VideoStorageTest(TestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.storage = PhotoStorage(Path(folder.name))

    def test_mp4_and_webm_under_limits(self) -> None:
        for header, mime, codec in (
            (MP4_HEADER, "video/mp4", "h264"),
            (WEBM_HEADER, "video/webm", "vp9"),
        ):
            with (
                self.subTest(mime=mime),
                patch(
                    "app.infrastructure.video_storage.run",
                    return_value=self.probe_result(duration="1.25", codec=codec),
                ) as run,
            ):
                payload = header + b"media"
                result = save_video(self.storage, BytesIO(payload))
                self.assertEqual(result.content_type, mime)
                self.assertEqual(result.size_bytes, len(payload))
                self.assertEqual(result.duration_ms, 1250)
                self.assertEqual(self.storage.path(result.key).read_bytes(), payload)
                command = run.call_args.args[0]
                self.assertEqual(
                    command[command.index("-protocol_whitelist") + 1], "file"
                )
                self.assertEqual(run.call_args.kwargs["timeout"], 10)

    def test_rejects_not_a_video_before_probing(self) -> None:
        for fake in (
            b"<html>",
            WEBM_HEADER.replace(b"webm", b"mkv "),
            b"\x1a\x45\xdf\xa3",
        ):
            with (
                self.subTest(fake=fake),
                patch("app.infrastructure.video_storage.run") as run,
            ):
                with self.assertRaises(InvalidVideoError):
                    save_video(self.storage, BytesIO(fake))
                run.assert_not_called()
        self.assertEqual(list(self.storage.root.iterdir()), [])

    def test_size_duration_and_bad_probes_remove_files(self) -> None:
        with patch("app.infrastructure.video_storage.MAX_VIDEO_BYTES", 10):
            with self.assertRaises(VideoTooLargeError):
                save_video(self.storage, BytesIO(MP4_HEADER))
        for probe, error in (
            (self.probe_result(duration="30.1"), VideoTooLongError),
            (self.probe_result(duration="NaN"), InvalidVideoError),
            (self.probe_result(duration="1.0", codec="mjpeg"), InvalidVideoError),
            (self.probe_result(duration="1.0", packets="0"), InvalidVideoError),
            (CompletedProcess("ffprobe", 1, b""), InvalidVideoError),
        ):
            with (
                self.subTest(probe=probe),
                patch("app.infrastructure.video_storage.run", return_value=probe),
                self.assertRaises(error),
            ):
                save_video(self.storage, BytesIO(MP4_HEADER))
        with (
            patch(
                "app.infrastructure.video_storage.run",
                side_effect=TimeoutExpired("ffprobe", 10),
            ),
            self.assertRaises(InvalidVideoError),
        ):
            save_video(self.storage, BytesIO(MP4_HEADER))
        self.assertEqual(list(self.storage.root.iterdir()), [])

    @staticmethod
    def probe_result(
        *, duration: str, codec: str = "h264", packets: str = "1"
    ) -> CompletedProcess[bytes]:
        return CompletedProcess(
            "ffprobe",
            0,
            json.dumps(
                {
                    "format": {"duration": duration},
                    "streams": [
                        {
                            "codec_type": "video",
                            "codec_name": codec,
                            "width": 64,
                            "height": 64,
                            "disposition": {"attached_pic": 0},
                            "nb_read_packets": packets,
                        }
                    ],
                }
            ).encode(),
        )
