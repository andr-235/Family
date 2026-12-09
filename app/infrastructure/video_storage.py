import json
from dataclasses import dataclass
from math import ceil, isfinite
from os import SEEK_END
from pathlib import Path
from subprocess import DEVNULL, PIPE, TimeoutExpired, run
from typing import BinaryIO
from uuid import UUID, uuid4

from app.core.logger import logger
from app.infrastructure.media_storage import MediaStorage

MAX_VIDEO_BYTES = 20_000_000
MAX_VIDEO_DURATION_MS = 30_000
MAX_VIDEO_PIXELS = 4096 * 2160
VIDEO_TYPES = ("video/mp4", "video/webm")
_MP4_BRANDS = {b"isom", b"iso2", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"M4V "}


class VideoTooLargeError(Exception):
    pass


class VideoTooLongError(Exception):
    pass


class InvalidVideoError(Exception):
    pass


class VideoProbeUnavailableError(Exception):
    pass


@dataclass(frozen=True)
class StoredVideo:
    key: UUID
    content_type: str
    size_bytes: int
    duration_ms: int


def save_video(storage: MediaStorage, file: BinaryIO) -> StoredVideo:
    size = file.seek(0, SEEK_END)
    if size > MAX_VIDEO_BYTES:
        raise VideoTooLargeError
    file.seek(0)
    content_type = _video_type(file.read(4096))
    file.seek(0)
    key = uuid4()
    storage.save(key, file)
    try:
        duration_ms = _probe(storage.path(key), content_type)
    except Exception:
        storage.remove([key])
        raise
    return StoredVideo(key, content_type, size, duration_ms)


def _video_type(header: bytes) -> str:
    if header[4:8] == b"ftyp" and 16 <= int.from_bytes(header[:4], "big") <= len(
        header
    ):
        end = int.from_bytes(header[:4], "big")
        brands = {header[8:12], *(header[i : i + 4] for i in range(16, end, 4))}
        if header[8:12] != b"qt  " and brands & _MP4_BRANDS:
            return "video/mp4"
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        try:
            size, start = _ebml_size(header, 4)
            end = start + size
            if end <= len(header):
                # The Matroska demuxer accepts both formats; check the WebM DocType.
                while start < end:
                    id_width = 9 - header[start].bit_length()
                    if not 1 <= id_width <= 4 or start + id_width >= end:
                        break
                    element = header[start : start + id_width]
                    size, start = _ebml_size(header, start + id_width)
                    if start + size > end:
                        break
                    if element == b"\x42\x82":
                        if header[start : start + size] == b"webm":
                            return "video/webm"
                        break
                    start += size
        except IndexError, ValueError:
            pass
    raise InvalidVideoError


def _ebml_size(data: bytes, offset: int) -> tuple[int, int]:
    width = 9 - data[offset].bit_length()
    if not 1 <= width <= 8 or offset + width > len(data):
        raise ValueError
    value = int.from_bytes(data[offset : offset + width], "big") ^ (1 << (7 * width))
    if value == (1 << (7 * width)) - 1:
        raise ValueError
    return value, offset + width


def _probe(path: Path, content_type: str) -> int:
    mp4 = content_type == "video/mp4"
    demuxer = "mov" if mp4 else "matroska,webm"
    formats = ["-enable_drefs", "0"] if mp4 else []
    video_path = str(path.resolve())
    try:
        probe = run(
            [
                "ffprobe",
                "-v",
                "error",
                "-max_alloc",
                "33554432",
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                demuxer,
                *formats,
                "-count_packets",
                "-show_entries",
                "format=duration:stream=codec_type,codec_name,width,height,duration,nb_read_packets"
                ":stream_disposition=attached_pic",
                "-of",
                "json",
                video_path,
            ],
            stdin=DEVNULL,
            stdout=PIPE,
            stderr=DEVNULL,
            timeout=10,
            check=False,
        )
    except OSError:
        logger.error("FFprobe could not start; video validation is unavailable")
        raise VideoProbeUnavailableError from None
    except TimeoutExpired:
        raise InvalidVideoError from None

    try:
        if probe.returncode:
            raise InvalidVideoError
        data = json.loads(probe.stdout)
        streams = data["streams"]
        video = [stream for stream in streams if stream["codec_type"] == "video"]
        if len(video) != 1 or len(streams) > 2:
            raise InvalidVideoError
        stream = video[0]
        if (
            stream["codec_name"] not in ({"h264"} if mp4 else {"vp8", "vp9", "av1"})
            or stream["disposition"]["attached_pic"]
            or not 1 <= stream["width"] * stream["height"] <= MAX_VIDEO_PIXELS
            or int(stream["nb_read_packets"]) < 1
        ):
            raise InvalidVideoError
        audio = {"aac"} if mp4 else {"opus", "vorbis"}
        if any(
            other["codec_type"] != "audio" or other["codec_name"] not in audio
            for other in streams
            if other is not stream
        ):
            raise InvalidVideoError
        duration = float(data["format"]["duration"])
        video_duration = float(stream.get("duration", duration))
        if not all(
            isfinite(value) and value > 0 for value in (duration, video_duration)
        ):
            raise InvalidVideoError
        duration = max(duration, video_duration)
        if duration > MAX_VIDEO_DURATION_MS / 1000:
            raise VideoTooLongError
        return ceil(duration * 1000)
    except (TypeError, ValueError, KeyError) as exc:
        raise InvalidVideoError from exc
