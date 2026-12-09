from pydantic import BaseModel


class StorageUsageResponse(BaseModel):
    photos_bytes: int
    videos_bytes: int
    total_bytes: int
    pending_cleanup_bytes: int
