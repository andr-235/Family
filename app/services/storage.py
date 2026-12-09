from dataclasses import dataclass

from app.repositories.storage import StorageRepository


@dataclass(frozen=True)
class StorageUsage:
    photos_bytes: int
    videos_bytes: int
    pending_cleanup_bytes: int

    @property
    def total_bytes(self) -> int:
        return self.photos_bytes + self.videos_bytes


class StorageService:
    def __init__(self, storage: StorageRepository) -> None:
        self.storage = storage

    async def usage(self) -> StorageUsage:
        return StorageUsage(*await self.storage.original_bytes())
