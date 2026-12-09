import os
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pydantic import ValidationError

from app.core.config import (
    AuthSettings,
    CorsSettings,
    InvitationSettings,
    LoggingSettings,
    MaintenanceSettings,
    RedisSettings,
)


class ConfigTest(TestCase):
    def test_file_only_and_required(self) -> None:
        env = {
            "AUTH_SESSION_TTL_HOURS": "99",
            "INVITATION_PUBLIC_ORIGIN": "https://ignored.example",
            "LOG_LEVEL": "ERROR",
        }
        with (
            TemporaryDirectory() as directory,
            chdir(directory),
            patch.dict(os.environ, env),
        ):
            for settings in (AuthSettings, InvitationSettings, LoggingSettings):
                with (
                    self.subTest(settings=settings.__name__),
                    self.assertRaises(ValidationError),
                ):
                    settings()

            Path(".env").write_text(
                "AUTH_SESSION_TTL_HOURS=8\n"
                "INVITATION_PUBLIC_ORIGIN=https://family.example\n"
                "LOG_LEVEL=DEBUG\n",
                encoding="utf-8",
            )
            self.assertEqual(AuthSettings().session_ttl_hours, 8)
            self.assertEqual(
                InvitationSettings().public_origin, "https://family.example"
            )
            self.assertEqual(LoggingSettings().level, "DEBUG")

    def test_runtime_timing_defaults_and_dotenv_overrides(self) -> None:
        with (
            TemporaryDirectory() as directory,
            chdir(directory),
            patch.dict(os.environ),
        ):
            os.environ.pop("REDIS_TIMEOUT_SECONDS", None)
            os.environ.pop("MAINTENANCE_CLEANUP_INTERVAL_SECONDS", None)
            self.assertEqual(RedisSettings().timeout_seconds, 0.25)
            self.assertEqual(MaintenanceSettings().cleanup_interval_seconds, 3600)

            Path(".env").write_text(
                "REDIS_TIMEOUT_SECONDS=0.5\nMAINTENANCE_CLEANUP_INTERVAL_SECONDS=120\n",
                encoding="utf-8",
            )
            self.assertEqual(RedisSettings().timeout_seconds, 0.5)
            self.assertEqual(MaintenanceSettings().cleanup_interval_seconds, 120)

            with patch.dict(
                os.environ,
                {
                    "REDIS_TIMEOUT_SECONDS": "0.75",
                    "MAINTENANCE_CLEANUP_INTERVAL_SECONDS": "240",
                },
            ):
                self.assertEqual(RedisSettings().timeout_seconds, 0.75)
                self.assertEqual(MaintenanceSettings().cleanup_interval_seconds, 240)

            Path(".env").write_text(
                "REDIS_TIMEOUT_SECONDS=0\nMAINTENANCE_CLEANUP_INTERVAL_SECONDS=-1\n",
                encoding="utf-8",
            )
            for settings in (RedisSettings, MaintenanceSettings):
                with (
                    self.subTest(settings=settings.__name__),
                    self.assertRaises(ValidationError),
                ):
                    settings()

    def test_cors_rejects_wildcard(self) -> None:
        with self.assertRaises(ValidationError):
            CorsSettings(allowed_origins=("*",))
