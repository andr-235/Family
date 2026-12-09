from uuid import UUID

from pydantic import AwareDatetime, BaseModel


class VideoUploadResponse(BaseModel):
    video_id: UUID
    expires_at: AwareDatetime


class VideoResponse(BaseModel):
    id: UUID
    url: str
    content_type: str
    size_bytes: int
    duration_ms: int
