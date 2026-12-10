import binascii
from base64 import b64decode
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

_PUSH_HOSTS = frozenset(
    {"fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com"}
)


def is_push_endpoint(endpoint: str) -> bool:
    # Only known push providers may receive outbound requests.
    try:
        url = urlsplit(endpoint)
    except ValueError:
        return False
    return (
        endpoint.isascii()
        and not any(ord(char) <= 32 or ord(char) == 127 for char in endpoint)
        and url.scheme == "https"
        and url.netloc in _PUSH_HOSTS
        and url.path.startswith("/")
        and not url.fragment
    )


class PushKeys(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    p256dh: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{87}=?$")]
    auth: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{22}={0,2}$")]

    @field_validator("p256dh", "auth")
    @classmethod
    def validate_key(cls, value: str) -> str:
        value = value.rstrip("=")
        try:
            raw = b64decode(
                value + "=" * (-len(value) % 4), altchars=b"-_", validate=True
            )
        except ValueError, binascii.Error:
            raise ValueError("Некорректный ключ подписки.") from None
        if not (len(raw) == 16 or (len(raw) == 65 and raw[0] == 4)):
            raise ValueError("Некорректный ключ подписки.")
        return value


class PushSubscriptionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    endpoint: Annotated[str, Field(max_length=2048)]
    keys: PushKeys

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, value: str) -> str:
        if not is_push_endpoint(value):
            raise ValueError("Провайдер push-подписки не поддерживается.")
        return value


class PushPresence(BaseModel):
    visible: StrictBool


class PushStatus(BaseModel):
    public_key: str | None = None
    subscribed: bool = False
