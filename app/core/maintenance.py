import asyncio
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.logger import logger
from app.infrastructure.media_storage import MediaStorage
from app.repositories.albums import AlbumsRepository
from app.repositories.comments import CommentsRepository
from app.repositories.photos import PhotosRepository
from app.repositories.posts import PostsRepository
from app.repositories.videos import VideosRepository
from app.services.albums import AlbumsService
from app.services.photos import PhotosService
from app.services.posts import PostsService
from app.services.videos import VideosService


async def purge_detached_media(
    session: AsyncSession,
    posts: PostsRepository,
    storage: MediaStorage,
    limit: int = 50,
) -> None:
    async with session.begin():
        for item in await posts.lock_media_cleanup(limit):
            if await asyncio.to_thread(storage.remove, [item.storage_key]):
                await posts.finish_media_cleanup(item)
            else:
                item.attempted_at = datetime.now(UTC)


async def _purge_deleted_posts(session: AsyncSession, storage: MediaStorage) -> None:
    photos = PhotosService(PhotosRepository(session), storage, session.begin)
    videos = VideosService(VideosRepository(session), storage, session.begin)
    posts = PostsRepository(session)
    albums = AlbumsService(AlbumsRepository(session), session.begin, posts)
    service = PostsService(
        posts, session.begin, photos, videos, albums, CommentsRepository(session)
    )
    deleted = await service.purge_deleted()
    if deleted:
        logger.info("Deleted posts cleaned up | count={}", deleted)


async def _purge_detached_media(session: AsyncSession, storage: MediaStorage) -> None:
    await purge_detached_media(session, PostsRepository(session), storage)


async def _purge_expired_photos(session: AsyncSession, storage: MediaStorage) -> None:
    await PhotosService(
        PhotosRepository(session), storage, session.begin
    ).purge_expired()


async def _purge_expired_videos(session: AsyncSession, storage: MediaStorage) -> None:
    await VideosService(
        VideosRepository(session), storage, session.begin
    ).purge_expired()


async def run_media_cleanup(
    factory: async_sessionmaker[AsyncSession],
    storage: MediaStorage,
    interval_seconds: int,
) -> None:
    phases = (
        ("deleted_posts", _purge_deleted_posts),
        ("detached_media", _purge_detached_media),
        ("expired_photos", _purge_expired_photos),
        ("expired_videos", _purge_expired_videos),
    )
    while True:
        for phase, purge in phases:
            try:
                async with factory() as session:
                    await purge(session, storage)
            except Exception as error:
                logger.warning(
                    "Media cleanup failed | phase={} | error_type={}",
                    phase,
                    type(error).__name__,
                )
        await asyncio.sleep(interval_seconds)
