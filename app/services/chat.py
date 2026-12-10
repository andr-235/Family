from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime
from typing import Literal, NamedTuple
from uuid import UUID

from app.models.chat import ChatAttachment, ChatMessage
from app.repositories.chat import ChatRepository, ChatState
from app.services.errors import (
    ChatMessageConflictError,
    ChatMessageForbiddenError,
    ChatMessageNotFoundError,
    InvalidChatMessageError,
)
from app.services.photos import PhotosService
from app.services.videos import VideosService

ChatMediaRef = tuple[Literal["photo", "video"], UUID]


class ChatPage(NamedTuple):
    items: list[ChatMessage]
    older_cursor: int | None
    newer_cursor: int | None


class ChatService:
    def __init__(
        self,
        repo: ChatRepository,
        photos: PhotosService,
        videos: VideosService,
        begin: Callable[[], AbstractAsyncContextManager[object]],
        *,
        changed: Callable[[], None] | None = None,
    ) -> None:
        self.repo = repo
        self.photos = photos
        self.videos = videos
        self.begin = begin
        self._changed = changed

    async def state(self, reader_id: UUID) -> ChatState:
        async with self.begin():
            return await self.repo.state(reader_id)

    async def page(
        self,
        reader_id: UUID,
        limit: int,
        *,
        before: int | None,
        after: int | None,
        around: UUID | None = None,
    ) -> ChatPage:
        async with self.begin():
            if around is not None:
                anchor = await self.repo.get(around)
                if anchor is None or anchor.deleted:
                    raise ChatMessageNotFoundError
                rows = await self._page_at(anchor.position, limit)
                if not any(row.id == around for row in rows):
                    raise ChatMessageNotFoundError
            elif before is None and after is None:
                rows = await self._opening_page(reader_id, limit)
            else:
                rows = await self.repo.list_visible(limit, before=before, after=after)
                if after is None:
                    rows.reverse()
            if not rows:
                return ChatPage([], None, None)
            start, end = rows[0].position, rows[-1].position
            return ChatPage(
                rows,
                start if await self.repo.has_relative(start, older=True) else None,
                end if await self.repo.has_relative(end, older=False) else None,
            )

    async def _opening_page(self, reader_id: UUID, limit: int) -> list[ChatMessage]:
        state = await self.repo.state(reader_id)
        if state.first_unread_id is not None:
            anchor = await self.repo.get(state.first_unread_id)
            if anchor is not None and not anchor.deleted:
                return await self._page_at(anchor.position, limit)
        return list(reversed(await self.repo.list_visible(limit)))

    async def _page_at(self, position: int, limit: int) -> list[ChatMessage]:
        older = await self.repo.list_visible(limit // 2, before=position)
        # Positions are integers; subtracting one makes the anchor inclusive.
        newer = await self.repo.list_visible(limit - len(older), after=position - 1)
        return list(reversed(older)) + newer

    async def send(
        self,
        message_id: UUID,
        author_id: UUID,
        text: str | None,
        reply_to_id: UUID | None,
        media: list[ChatMediaRef],
    ) -> tuple[ChatMessage, bool]:
        async with self.begin():
            await self.repo.lock_sends()
            existing = await self.repo.get(message_id)
            if existing is not None:
                if existing.author_id != author_id:
                    raise ChatMessageConflictError
                if existing.deleted:
                    raise ChatMessageNotFoundError
                return existing, False
            if text is None and not media:
                raise InvalidChatMessageError
            reply = None
            if reply_to_id is not None:
                reply = await self.repo.get(reply_to_id)
                if reply is None or reply.deleted:
                    raise ChatMessageNotFoundError
            attachments = await self._attachments(author_id, media, [])
            message = ChatMessage(
                id=message_id,
                author_id=author_id,
                text=text,
                reply_to_id=reply_to_id,
                reply=reply,
                created_at=datetime.now(UTC),
                attachments=attachments,
            )
            await self.repo.add(message)
        if self._changed is not None:
            self._changed()
        return message, True

    async def _attachments(
        self, author_id: UUID, refs: list[ChatMediaRef], existing: list[ChatAttachment]
    ) -> list[ChatAttachment]:
        old = {(item.type, item.id): item for item in existing}
        pending_photos = [
            media_id
            for kind, media_id in refs
            if kind == "photo" and (kind, media_id) not in old
        ]
        photos = (
            await self.photos.claim_uploads(author_id, pending_photos)
            if pending_photos
            else {}
        )
        result = []
        for position, (kind, media_id) in enumerate(refs, 1):
            previous = old.get((kind, media_id))
            duration = None
            if previous is not None:
                key, mime, size, duration = (
                    previous.storage_key,
                    previous.content_type,
                    previous.size_bytes,
                    previous.duration_ms,
                )
            elif kind == "photo":
                photo = photos[media_id]
                key, mime, size = photo.key, photo.content_type, photo.size_bytes
            else:
                video = await self.videos.claim_upload(author_id, media_id)
                key, mime, size, duration = (
                    video.id,
                    video.content_type,
                    video.size_bytes,
                    video.duration_ms,
                )
            result.append(
                ChatAttachment(
                    position=position,
                    type=kind,
                    id=media_id,
                    storage_key=key,
                    content_type=mime,
                    size_bytes=size,
                    duration_ms=duration,
                )
            )
        return result

    async def _owned(self, message_id: UUID, author_id: UUID) -> ChatMessage:
        message = await self.repo.get(message_id, lock=True)
        if message is None or message.deleted:
            raise ChatMessageNotFoundError
        if message.author_id != author_id:
            raise ChatMessageForbiddenError
        return message

    async def edit(
        self,
        message_id: UUID,
        author_id: UUID,
        *,
        text: str | None,
        update_text: bool,
        media: list[ChatMediaRef] | None,
    ) -> ChatMessage:
        async with self.begin():
            message = await self._owned(message_id, author_id)
            next_text = text if update_text else message.text
            if next_text is None and not (
                message.attachments if media is None else media
            ):
                raise InvalidChatMessageError
            current = [(item.type, item.id) for item in message.attachments]
            changed = next_text != message.text or (
                media is not None and media != current
            )
            if changed:
                now = datetime.now(UTC)
                if media is not None and media != current:
                    attachments = await self._attachments(
                        author_id, media, message.attachments
                    )
                    await self.repo.replace_attachments(message, attachments, now)
                message.text = next_text
                message.edited_at = now
        if changed and self._changed is not None:
            self._changed()
        return message

    async def delete(self, message_id: UUID, author_id: UUID) -> None:
        async with self.begin():
            message = await self._owned(message_id, author_id)
            now = datetime.now(UTC)
            if message.attachments:
                await self.repo.replace_attachments(message, [], now)
            message.text = None
            message.deleted_at = now
        if self._changed is not None:
            self._changed()

    async def mark_read(self, reader_id: UUID, through_message_id: UUID) -> ChatState:
        async with self.begin():
            message = await self.repo.get(through_message_id)
            if message is None or message.deleted or message.author_id == reader_id:
                raise ChatMessageNotFoundError
            changed = await self.repo.advance_read(reader_id, message.position)
            state = await self.repo.state(reader_id)
        if changed and self._changed is not None:
            self._changed()
        return state
