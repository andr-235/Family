from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    computed_field,
    field_validator,
    model_validator,
)

from app.core.post_limits import MAX_PHOTOS
from app.schemas.attachments import AttachmentRef
from app.services.chat import ChatMediaRef

ChatText = Annotated[str, Field(max_length=4000)]
ChatPosition = Annotated[int, Field(ge=1, le=2**63 - 1)]


class ChatEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: ChatText | None = None
    attachments: Annotated[list[AttachmentRef], Field(max_length=MAX_PHOTOS)] = Field(
        default_factory=list
    )

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str | None) -> str | None:
        if value is not None and "\x00" in value:
            raise ValueError("Текст не может содержать нулевой символ.")
        return (value.strip() or None) if value is not None else None

    @field_validator("attachments")
    @classmethod
    def validate_attachments(cls, value: list[AttachmentRef]) -> list[AttachmentRef]:
        if any(item.type == "video" for item in value) and len(value) != 1:
            raise ValueError("Можно отправить группу фото или одно видео.")
        if len({item.id for item in value}) != len(value):
            raise ValueError("Вложения не должны повторяться.")
        return value

    def media_refs(self) -> list[ChatMediaRef]:
        return [(item.type, item.id) for item in self.attachments]


class ChatSend(ChatEdit):
    id: UUID
    reply_to_id: UUID | None = None


class ChatSocketAuth(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    type: Literal["auth"]
    token: Annotated[SecretStr, Field(min_length=1, max_length=128)]

    @field_validator("token")
    @classmethod
    def validate_token(cls, value: SecretStr) -> SecretStr:
        token = value.get_secret_value()
        if not (
            token.isascii() and all(char.isalnum() or char in "_-" for char in token)
        ):
            raise ValueError("Invalid session token")
        return value


class ChatHistoryQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=30, ge=1, le=100)
    before: ChatPosition | None = None
    after: Annotated[int, Field(ge=0, le=2**63 - 1)] | None = None
    around: UUID | None = None

    @model_validator(mode="after")
    def one_direction(self) -> Self:
        if (
            sum(value is not None for value in (self.before, self.after, self.around))
            > 1
        ):
            raise ValueError("Укажи только один параметр: before, after или around.")
        return self


class ChatMarkRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    through_message_id: UUID


class ChatQuote(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    author_id: UUID
    text: str | None
    deleted: bool

    @field_validator("text")
    @classmethod
    def excerpt(cls, value: str | None) -> str | None:
        if value is not None and len(value) > 120:
            return value[:119] + "…"
        return value


class ChatMediaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    position: int
    type: Literal["photo", "video"]
    content_type: str
    size_bytes: int
    duration_ms: int | None

    @computed_field
    @property
    def url(self) -> str:
        return f"/api/v1/{self.type}s/{self.id}"


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    author_id: UUID
    position: int
    text: str | None
    reply_to_id: UUID | None
    reply: ChatQuote | None
    created_at: AwareDatetime
    edited_at: AwareDatetime | None
    attachments: list[ChatMediaResponse]


class ChatPageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    items: list[ChatMessageResponse]
    older_cursor: int | None
    newer_cursor: int | None


class ChatStateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    unread_count: int
    first_unread_id: UUID | None
    own_read_position: int
    partner_read_position: int
