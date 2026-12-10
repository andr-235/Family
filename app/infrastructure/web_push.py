import requests
from pywebpush import WebPushException, webpush

from app.core.config import PushSettings
from app.schemas.chat_push import is_push_endpoint


class WebPushSender:
    def __init__(self, settings: PushSettings) -> None:
        self.settings = settings

    def send(self, endpoint: str, p256dh: str, auth: str) -> bool:
        """Return false only for an endpoint that should no longer be used."""
        key = self.settings.private_key
        if key is None:
            return True
        if not is_push_endpoint(endpoint):
            return False
        with requests.Session() as session:
            session.max_redirects = 0
            try:
                webpush(
                    subscription_info={
                        "endpoint": endpoint,
                        "keys": {"p256dh": p256dh, "auth": auth},
                    },
                    data=None,
                    vapid_private_key=key.get_secret_value(),
                    vapid_claims={"sub": self.settings.subject},
                    headers={"Topic": "family-chat"},
                    timeout=5,
                    ttl=120,
                    requests_session=session,
                )
            except WebPushException as error:
                if error.response is not None and error.response.status_code in {
                    404,
                    410,
                }:
                    return False
                raise
        return True
