from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.media_cleanup import PendingMediaDeletion


def queue_media_cleanup(
    session: AsyncSession, files: dict[UUID, tuple[int, bool]], now: datetime
) -> None:
    session.add_all(
        PendingMediaDeletion(
            storage_key=key, size_bytes=size, is_video=is_video, attempted_at=now
        )
        for key, (size, is_video) in files.items()
    )
