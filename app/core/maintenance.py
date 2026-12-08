import asyncio

from loguru import logger
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.photo_storage import PhotoStorage
from app.repositories.posts import PostsRepository
from app.services.posts import PostsService

CLEANUP_INTERVAL_SECONDS = 3600


async def purge_posts_periodically(
    factory: async_sessionmaker[AsyncSession], storage: PhotoStorage
) -> None:
    while True:
        await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)
        try:
            async with factory() as session:
                service = PostsService(PostsRepository(session), storage, session.begin)
                deleted = await service.purge_expired()
        except SQLAlchemyError as error:
            logger.warning("Post cleanup failed | error_type={}", type(error).__name__)
        else:
            if deleted:
                logger.info("Expired posts cleaned up | count={}", deleted)
