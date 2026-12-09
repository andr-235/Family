from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock
from uuid import uuid4

from app.infrastructure.http.dependencies import get_accounts_service, get_auth_service
from app.services.accounts import AccountsService
from app.services.auth import AuthService
from app.services.errors import PostNotFoundError
from main import app
from tests.http_helpers import request


class PostsSeenTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.account_id = uuid4()
        self.auth = Mock(spec_set=AuthService)
        self.auth.current_account.side_effect = {
            "member": SimpleNamespace(id=self.account_id, role="member")
        }.get
        self.service = Mock(spec_set=AccountsService)
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_accounts_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.clear)

    async def test_explicit_mark_uses_current_account_and_never_touches_comments(
        self,
    ) -> None:
        path = "/api/v1/me/posts-seen"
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
        self.service.mark_posts_seen.side_effect = PostNotFoundError
        self.assertEqual(
            (await request(app, "PUT", path, bearer="member", payload=payload))[0], 404
        )
