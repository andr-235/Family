from pydantic import BaseModel, ConfigDict

from app.models.post_like import LikeType


class PostLikeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: LikeType
