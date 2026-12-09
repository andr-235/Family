import asyncio
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, Mock, call, patch

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.maintenance import run_media_cleanup
from app.infrastructure.media_storage import MediaStorage


class MediaCleanupTest(IsolatedAsyncioTestCase):
    async def test_first_pass_runs_immediately_and_each_phase_gets_own_session(
        self,
    ) -> None:
        contexts = [MagicMock() for _ in range(8)]
        sessions = [context.__aenter__.return_value for context in contexts]
        factory = Mock(spec=async_sessionmaker, side_effect=contexts)
        storage = Mock(spec=MediaStorage)
        with (
            patch("app.core.maintenance._purge_deleted_posts") as deleted,
            patch("app.core.maintenance._purge_detached_media") as detached,
            patch("app.core.maintenance._purge_expired_photos") as photos,
            patch("app.core.maintenance._purge_expired_videos") as videos,
            patch("app.core.maintenance.logger") as logger,
            patch(
                "app.core.maintenance.asyncio.sleep", new_callable=AsyncMock
            ) as sleep,
        ):
            deleted.side_effect = [SQLAlchemyError("secret db input"), None]
            detached.side_effect = [RuntimeError("secret file path"), None]

            async def check_delay(seconds: int) -> None:
                self.assertEqual(seconds, 10)
                if sleep.await_count == 1:
                    self.assertEqual(factory.call_count, 4)
                    videos.assert_awaited_once_with(sessions[3], storage)
                else:
                    self.assertEqual(factory.call_count, 8)
                    raise asyncio.CancelledError

            sleep.side_effect = check_delay
            with self.assertRaises(asyncio.CancelledError):
                await run_media_cleanup(factory, storage, 10)

        for index, purge in enumerate((deleted, detached, photos, videos)):
            self.assertEqual(
                purge.await_args_list,
                [call(sessions[index], storage), call(sessions[index + 4], storage)],
            )
        for context in contexts:
            context.__aexit__.assert_awaited_once()
        warning = "Media cleanup failed | phase={} | error_type={}"
        self.assertEqual(
            logger.warning.call_args_list,
            [
                call(warning, "deleted_posts", "SQLAlchemyError"),
                call(warning, "detached_media", "RuntimeError"),
            ],
        )

    async def test_cancellation_closes_session_and_stops_before_next_phase(
        self,
    ) -> None:
        context = MagicMock()
        factory = Mock(spec=async_sessionmaker, return_value=context)
        storage = Mock(spec=MediaStorage)
        with (
            patch(
                "app.core.maintenance._purge_deleted_posts",
                side_effect=asyncio.CancelledError,
            ),
            patch("app.core.maintenance._purge_detached_media") as detached,
            patch("app.core.maintenance.logger") as logger,
        ):
            with self.assertRaises(asyncio.CancelledError):
                await run_media_cleanup(factory, storage, 10)
        factory.assert_called_once()
        detached.assert_not_awaited()
        context.__aexit__.assert_awaited_once()
        logger.warning.assert_not_called()
