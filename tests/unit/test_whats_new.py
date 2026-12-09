from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock
from uuid import uuid4

from app.api.dependencies import get_auth_service
from app.api.whats_new import get_whats_new_service
from app.services.auth import AuthService
from app.services.errors import PostNotFoundError
from app.services.whats_new import WhatsNewService
from main import app
from tests.http_helpers import request


class WhatsNewTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.account_id = uuid4()
        self.auth = Mock(spec_set=AuthService)
        self.auth.current_account.side_effect = {
            "member": SimpleNamespace(id=self.account_id, role="member")
        }.get
        self.service = Mock(spec_set=WhatsNewService)
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_whats_new_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.clear)

    async def test_summary_is_private_and_does_not_change_seen_state(self) -> None:
        post_id, comment_id = uuid4(), uuid4()
        now = datetime.now(UTC)
        self.service.summary.return_value = (
            [SimpleNamespace(id=post_id, text=None, created_at=now)],
            [
                SimpleNamespace(
                    id=comment_id, post_id=post_id, text="мило", created_at=now
                )
            ],
        )
        path = "/api/v1/me/whats-new?limit=1"
        self.assertEqual((await request(app, "GET", path))[0], 401)
        self.service.summary.assert_not_awaited()
        status, headers, body = await request(app, "GET", path, bearer="member")
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        assert isinstance(body, dict)
        self.assertEqual(body["posts"][0]["id"], str(post_id))
        self.assertEqual(body["comments"][0]["post_id"], str(post_id))
        self.assertEqual(body["comments"][0]["id"], str(comment_id))
        self.service.summary.assert_awaited_once_with(self.account_id, 1)
        self.service.mark_posts_seen.assert_not_awaited()

    async def test_explicit_mark_uses_current_account_and_never_touches_comments(
        self,
    ) -> None:
        path = "/api/v1/me/whats-new/posts-seen"
        post_id = uuid4()
        payload = {"through_post_id": str(post_id)}
        self.assertEqual((await request(app, "PUT", path, payload=payload))[0], 401)
        self.service.mark_posts_seen.assert_not_awaited()
        status, headers, body = await request(
            app, "PUT", path, bearer="member", payload=payload
        )
        self.assertEqual((status, body), (204, None))
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.service.mark_posts_seen.assert_awaited_once_with(self.account_id, post_id)
        self.service.summary.assert_not_awaited()
        self.service.mark_posts_seen.side_effect = PostNotFoundError
        self.assertEqual(
            (await request(app, "PUT", path, bearer="member", payload=payload))[0], 404
        )
