from __future__ import annotations

from base64 import b64decode, urlsafe_b64encode
from datetime import timedelta
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict


class FeedCursor(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    version: Literal[1] = 1
    snapshot: AwareDatetime
    after: tuple[AwareDatetime, UUID] | None = None
    pinned_id: UUID | None = None

    def encode(self) -> str:
        return urlsafe_b64encode(self.model_dump_json().encode()).decode().rstrip("=")

    @classmethod
    def decode(cls, token: str) -> FeedCursor:
        cursor = cls.model_validate_json(
            b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True)
        )
        if cursor.snapshot.utcoffset() != timedelta(0) or (
            cursor.after
            and (
                cursor.after[0].utcoffset() != timedelta(0)
                or cursor.after[0] > cursor.snapshot
            )
        ):
            # Callers replace this error, so the message is not part of the contract.
            raise ValueError("Invalid feed cursor timestamp")  # pragma: no mutate
        return cursor
