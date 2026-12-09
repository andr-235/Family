import asyncio
import json
import os
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from io import BytesIO, StringIO
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID
from zipfile import ZipFile

from sqlalchemy import select, update

from app.cli import create_owner
from app.console.accounts import run_accounts_cli
from app.core.utils.tokens import hash_token
from app.models.post import Post
from app.models.post_comment import PostComment
from app.models.post_photo import PostPhoto
from app.models.session import LoginSession
from app.repositories.posts import PostsRepository
from app.services.posts import PostsService
from main import app
from tests.http_helpers import png, request

PREFIX = "/api/v1"
INVITES = f"{PREFIX}/invitations"
POSTS = f"{PREFIX}/posts"
ORIGIN = "https://family.example"
PASSWORD = "disposable-family-ci-password"


@skipUnless(
    os.environ.get("GITHUB_ACTIONS") == "true"
    and os.environ.get("POSTGRES_DB") == "family_http_ci",
    "Requires the isolated API database in GitHub Actions",
)
class FamilyHttpIntegrationTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        photos = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"MEDIA_ROOT": photos}))
        await self.enterAsyncContext(app.router.lifespan_context(app))

    async def test_family_workflow(self) -> None:
        await self._bootstrap_owner()
        owner = await self._login("owner")
        await self._check_login_limit()
        owner_id = await self._check_sessions(owner)
        member = await self._invite_member(owner)
        await self._check_profiles(owner, owner_id, member)
        await self._check_posts(owner, owner_id, member)
        await self._check_archive(owner, member)
        await self._check_albums(owner, member)
        await self._check_video(owner, member)

    async def _check_video(self, owner: str, member: str) -> None:
        with TemporaryDirectory() as folder:
            fixture = Path(folder) / "short.mp4"
            run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=red:s=64x64:r=10:d=1",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(fixture),
                ],
                check=True,
                timeout=20,
            )
            original = fixture.read_bytes()

        status, _, post = await request(
            app, "POST", POSTS, bearer=owner, form=[("video", original)]
        )
        self.assertEqual(status, 201)
        assert isinstance(post, dict)
        item = post["video"]
        assert isinstance(item, dict)
        self.assertEqual(item["content_type"], "video/mp4")
        self.assertEqual(item["size_bytes"], len(original))
        self.assertEqual(item["duration_ms"], 1000)
        url = item["url"]
        await self._status(401, "GET", url)
        status, headers, chunk = await request(
            app, "GET", url, bearer=member, extra_headers=((b"range", b"bytes=0-31"),)
        )
        self.assertEqual((status, chunk), (206, original[:32]))
        self.assertEqual(headers.get(b"cache-control"), b"private, no-store")

        post_url = f"{POSTS}/{post['id']}"
        await self._status(204, "DELETE", post_url, bearer=owner)
        await self._status(404, "GET", url, bearer=member)
        await self._status(200, "POST", f"{post_url}/restore", bearer=owner)
        status, _, video = await request(app, "GET", url, bearer=member)
        self.assertEqual((status, video), (200, original))

        status, _, data = await request(
            app, "GET", f"{PREFIX}/export.zip", bearer=owner
        )
        self.assertEqual(status, 200)
        assert isinstance(data, bytes)
        with ZipFile(BytesIO(data)) as archive:
            self.assertEqual(archive.read(f"posts/{post['id']}/video.mp4"), original)

    async def test_cors_preflight(self) -> None:
        for origin, expected in ((ORIGIN, 200), ("https://other.example", 400)):
            with self.subTest(origin=origin):
                status, headers, _ = await request(
                    app,
                    "OPTIONS",
                    POSTS,
                    extra_headers=(
                        (b"origin", origin.encode()),
                        (b"access-control-request-method", b"PATCH"),
                        (
                            b"access-control-request-headers",
                            b"authorization, content-type",
                        ),
                    ),
                )
                self.assertEqual(status, expected)
                self.assertEqual(
                    headers.get(b"access-control-allow-origin"),
                    origin.encode() if expected == 200 else None,
                )

    async def _bootstrap_owner(self) -> None:
        output = StringIO()
        with (
            patch("sys.argv", ["family", "create-owner"]),
            patch("app.console.accounts.sys.stdin.isatty", return_value=True),
            patch("builtins.input", return_value=" Owner "),
            patch("app.console.accounts.getpass", side_effect=[PASSWORD, PASSWORD]),
            redirect_stdout(output),
        ):
            await run_accounts_cli(create_owner)
        self.assertIn("Владелец создан:", output.getvalue())
        self.assertNotIn(PASSWORD, output.getvalue())
        self.assertIsNone(await create_owner("second-owner", PASSWORD))

    async def _login(self, login: str) -> str:
        status, headers, data = await request(
            app,
            "POST",
            f"{PREFIX}/auth/login",
            payload={"login": login, "password": PASSWORD},
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers.get(b"cache-control"), b"no-store")
        assert isinstance(data, dict)
        self.assertEqual(set(data), {"access_token", "token_type", "expires_at"})
        self.assertEqual(data["token_type"], "bearer")
        token = data["access_token"]
        assert isinstance(token, str)
        return token

    async def _check_login_limit(self) -> None:
        path = f"{PREFIX}/auth/login"

        # Four failures followed by a successful login must clear the counter.
        for _ in range(4):
            await self._status(
                401, "POST", path, payload={"login": "owner", "password": "wrong"}
            )
        await self._login("owner")
        await self._status(
            401, "POST", path, payload={"login": " Owner ", "password": "wrong"}
        )

        for _ in range(5):
            await self._status(
                401,
                "POST",
                path,
                payload={"login": " Not-Registered ", "password": "wrong"},
            )

        last_wait = 300
        for login in ("not-registered", "NOT-REGISTERED"):
            status, headers, _ = await request(
                app, "POST", path, payload={"login": login, "password": "wrong"}
            )
            self.assertEqual(status, 429)
            wait = int(headers[b"retry-after"])
            self.assertTrue(1 <= wait <= last_wait)
            last_wait = wait

        await self._login("owner")

    async def _check_sessions(self, owner: str) -> str:
        login = f"{PREFIX}/auth/login"
        wrong = await request(
            app, "POST", login, payload={"login": "owner", "password": "wrong"}
        )
        missing = await request(
            app, "POST", login, payload={"login": "missing", "password": "wrong"}
        )
        self.assertEqual((wrong[0], wrong[2]), (missing[0], missing[2]))
        self.assertEqual(wrong[0], 401)

        me = f"{PREFIX}/me"
        await self._status(401, "GET", me)
        status, headers, account = await request(app, "GET", me, bearer=owner)
        self.assertEqual(status, 200)
        self.assertEqual(headers.get(b"cache-control"), b"private, no-store")
        assert isinstance(account, dict)
        self.assertEqual(set(account), {"id", "login", "role", "created_at"})
        self.assertEqual((account["login"], account["role"]), ("owner", "owner"))
        owner_id = account["id"]
        assert isinstance(owner_id, str)

        revoked = await self._login("owner")
        result = await request(app, "POST", f"{PREFIX}/auth/logout", bearer=revoked)
        self.assertEqual((result[0], result[2]), (204, None))
        await self._status(401, "GET", me, bearer=revoked)
        await self._status(401, "POST", f"{PREFIX}/auth/logout", bearer=revoked)
        await self._status(200, "GET", me, bearer=owner)

        expired = await self._login("owner")
        now = datetime.now(UTC)
        async with app.state.session_factory() as session, session.begin():
            await session.execute(
                update(LoginSession)
                .where(LoginSession.token_hash == hash_token(expired))
                .values(
                    created_at=now - timedelta(hours=2),
                    expires_at=now - timedelta(hours=1),
                )
            )
        await self._status(401, "GET", me, bearer=expired)
        return owner_id

    async def _invite_member(self, owner: str) -> str:
        await self._status(401, "POST", INVITES)
        status, headers, invitation = await request(app, "POST", INVITES, bearer=owner)
        self.assertEqual(status, 201)
        self.assertEqual(headers.get(b"cache-control"), b"no-store")
        assert isinstance(invitation, dict)
        url = urlsplit(invitation["invite_url"])
        self.assertEqual(
            (url.scheme, url.netloc, url.path), ("https", "family.example", "/invite")
        )
        self.assertEqual(url.query, "")
        token = parse_qs(url.fragment)["token"][0]

        accept = f"{INVITES}/accept"
        await self._status(
            409,
            "POST",
            accept,
            payload={"token": token, "login": "owner", "password": PASSWORD},
        )
        payload = {"token": token, "login": "member", "password": PASSWORD}
        status, _, account = await request(app, "POST", accept, payload=payload)
        self.assertEqual(status, 201)
        assert isinstance(account, dict)
        self.assertEqual(set(account), {"id", "login", "role", "created_at"})
        self.assertEqual(account["role"], "member")
        await self._status(400, "POST", accept, payload=payload)
        member = await self._login("member")
        await self._status(403, "POST", INVITES, bearer=member)
        await self._status(409, "POST", INVITES, bearer=owner)
        return member

    async def _check_profiles(self, owner: str, owner_id: str, member: str) -> None:
        seen = f"{PREFIX}/profiles"
        name = f"{PREFIX}/me/profile"
        avatar_upload = f"{PREFIX}/me/avatar"
        await self._status(401, "GET", seen)
        await self._status(
            204,
            "PATCH",
            name,
            bearer=owner,
            payload={"display_name": "Тестовый профиль"},
        )

        async def profile_for() -> dict:
            status, _, profiles = await request(app, "GET", seen, bearer=member)
            self.assertEqual(status, 200)
            assert isinstance(profiles, list)
            return next(profile for profile in profiles if profile["id"] == owner_id)

        self.assertEqual((await profile_for())["display_name"], "Тестовый профиль")
        status, _, _ = await request(
            app, "PUT", avatar_upload, bearer=owner, raw_body=png("teal")
        )
        self.assertEqual(status, 204)
        revision = (await profile_for())["avatar_revision"]
        self.assertIsNotNone(revision)
        avatar = f"{seen}/{owner_id}/avatar/{revision}"
        await self._status(401, "GET", avatar)
        status, headers, body = await request(app, "GET", avatar, bearer=member)
        self.assertEqual(status, 200)
        self.assertEqual(headers.get(b"cache-control"), b"private, no-store")
        self.assertEqual(headers.get(b"content-type"), b"image/jpeg")
        assert isinstance(body, bytes)
        self.assertTrue(body.startswith(b"\xff\xd8"))

        status, _, _ = await request(
            app, "PUT", avatar_upload, bearer=owner, raw_body=png("yellow")
        )
        self.assertEqual(status, 204)
        current_revision = (await profile_for())["avatar_revision"]
        self.assertNotEqual(current_revision, revision)
        await self._status(404, "GET", avatar, bearer=member)
        await self._status(204, "DELETE", avatar_upload, bearer=owner)
        self.assertIsNone((await profile_for())["avatar_revision"])
        await self._status(
            404, "GET", f"{seen}/{owner_id}/avatar/{current_revision}", bearer=member
        )
        await self._status(
            204, "PATCH", name, bearer=owner, payload={"display_name": None}
        )
        self.assertEqual((await profile_for())["display_name"], "owner")
        status, _, current = await request(app, "GET", f"{PREFIX}/me", bearer=owner)
        self.assertEqual(status, 200)
        assert isinstance(current, dict)
        self.assertEqual(current["login"], "owner")

    async def _check_posts(self, owner: str, owner_id: str, member: str) -> None:
        red, blue = png("red"), png("blue")
        status, _, initial = await request(
            app,
            "POST",
            POSTS,
            bearer=owner,
            form=[("text", "caption"), ("photos", red), ("photos", blue)],
        )
        self.assertEqual(status, 201)
        assert isinstance(initial, dict)
        self.assertEqual(initial["author_id"], owner_id)
        post_url = f"{POSTS}/{initial['id']}"
        comments = await self._check_comments(post_url, owner, member)
        first, second = initial["photos"]
        await self._status(401, "GET", first["url"])
        status, headers, data = await request(app, "GET", first["url"], bearer=member)
        self.assertEqual((status, data), (200, red))
        self.assertEqual(headers.get(b"content-type"), b"image/png")
        self.assertEqual(headers.get(b"cache-control"), b"private, no-store")
        await self._status(
            403, "PATCH", post_url, bearer=member, form=[("text", "denied")]
        )
        await self._status(403, "DELETE", post_url, bearer=member)

        await self._status(
            415,
            "PATCH",
            post_url,
            bearer=owner,
            form=[
                ("text", "must roll back"),
                ("photo_order", '[{"upload":0}]'),
                ("photos", b"bad"),
            ],
        )
        status, _, unchanged = await request(app, "GET", post_url, bearer=member)
        self.assertEqual((status, unchanged), (200, initial))

        status, _, edited = await request(
            app,
            "PATCH",
            post_url,
            bearer=owner,
            form=[("text", ""), ("photo_order", json.dumps([{"id": second["id"]}]))],
        )
        self.assertEqual(status, 200)
        assert isinstance(edited, dict)
        self.assertIsNone(edited["text"])
        self.assertEqual(edited["photos"], [{**second, "position": 1}])
        await self._status(404, "GET", first["url"], bearer=owner)

        await self._status(
            201, "POST", POSTS, bearer=member, form=[("text", "by member")]
        )
        status, _, feed = await request(
            app, "GET", f"{POSTS}?limit=1&offset=1", bearer=member
        )
        self.assertEqual(
            (status, feed),
            (
                200,
                {
                    "items": [edited],
                    "limit": 1,
                    "offset": 1,
                    "next_offset": None,
                    "previous_offset": 0,
                },
            ),
        )
        await self._check_pin(post_url, owner, member)
        status, _, body = await request(app, "DELETE", post_url, bearer=owner)
        self.assertEqual((status, body), (204, None))
        for token in (owner, member):
            await self._status(404, "GET", post_url, bearer=token)
            await self._status(404, "GET", second["url"], bearer=token)
            await self._status(404, "GET", f"{post_url}/comments", bearer=token)
        await self._status(
            404,
            "POST",
            f"{post_url}/comments",
            bearer=member,
            payload={"text": "Cannot comment on a hidden post"},
        )
        status, _, remaining = await request(app, "GET", POSTS, bearer=owner)
        self.assertEqual(status, 200)
        assert isinstance(remaining, dict)
        self.assertEqual([post["text"] for post in remaining["items"]], ["by member"])
        await self._status(404, "PUT", f"{post_url}/pin", bearer=member)
        await self._check_restore(owner, member, edited, first["url"], comments)

    async def _check_pin(self, first_url: str, owner: str, member: str) -> None:
        async def feed(token: str, query: str = "") -> list[dict]:
            status, _, data = await request(app, "GET", POSTS + query, bearer=token)
            self.assertEqual(status, 200)
            assert isinstance(data, dict)
            return data["items"]

        first_id = first_url.rsplit("/", 1)[-1]
        second_id = (await feed(owner))[0]["id"]
        second_url = f"{POSTS}/{second_id}/pin"
        await self._status(401, "PUT", f"{first_url}/pin")
        await self._status(204, "PUT", f"{first_url}/pin", bearer=member)
        for token in (owner, member):
            items = await feed(token, "?pin_first=true&limit=1")
            self.assertEqual(
                [(item["id"], item["pinned"]) for item in items], [(first_id, True)]
            )
            self.assertEqual(
                (await feed(token, "?pin_first=true&limit=1&offset=1"))[0]["id"],
                second_id,
            )
            self.assertEqual((await feed(token))[0]["id"], second_id)

        cursor_path = f"{POSTS}?pagination=cursor&limit=1"
        status, _, first_page = await request(app, "GET", cursor_path, bearer=owner)
        self.assertEqual(status, 200)
        assert isinstance(first_page, dict)
        self.assertEqual([item["id"] for item in first_page["items"]], [first_id])
        self.assertIsInstance(first_page["next_cursor"], str)

        await self._status(204, "PUT", second_url, bearer=owner)
        status, _, second_page = await request(
            app,
            "GET",
            f"{cursor_path}&cursor={first_page['next_cursor']}",
            bearer=owner,
        )
        self.assertEqual(status, 200)
        assert isinstance(second_page, dict)
        self.assertEqual([item["id"] for item in second_page["items"]], [second_id])
        self.assertIsNone(second_page["next_cursor"])
        self.assertEqual(
            [item["id"] for item in await feed(member) if item["pinned"]], [second_id]
        )
        await self._status(204, "DELETE", f"{first_url}/pin", bearer=member)
        self.assertTrue((await feed(member))[0]["pinned"])
        await self._status(204, "DELETE", second_url, bearer=member)
        self.assertFalse(any(item["pinned"] for item in await feed(owner)))
        await self._status(204, "PUT", f"{first_url}/pin", bearer=owner)

    async def _check_comments(self, post_url: str, owner: str, member: str) -> list:
        url = f"{post_url}/comments"
        await self._status(401, "GET", url)
        await self._status(401, "POST", url, payload={"text": "private"})
        for text in ("   ", "a" * 1001, "bad\x00text"):
            await self._status(422, "POST", url, bearer=member, payload={"text": text})
        status, _, first = await request(
            app, "POST", url, bearer=owner, payload={"text": " First "}
        )
        self.assertEqual(status, 201)
        assert isinstance(first, dict)
        self.assertEqual(first["text"], "First")
        status, _, second = await request(
            app, "POST", url, bearer=member, payload={"text": "Second"}
        )
        self.assertEqual(status, 201)
        assert isinstance(second, dict)
        self.assertNotEqual(first["author_id"], second["author_id"])
        for token in (owner, member):
            status, headers, items = await request(app, "GET", url, bearer=token)
            self.assertEqual((status, items), (200, [first, second]))
            self.assertEqual(headers.get(b"cache-control"), b"private, no-store")
        await self._check_unread_comments(post_url, owner, member, first, second)
        first_url = f"{url}/{first['id']}"
        await self._status(401, "PATCH", first_url, payload={"text": "Private"})
        await self._status(
            403, "PATCH", first_url, bearer=member, payload={"text": "Other"}
        )
        await self._status(422, "PATCH", first_url, bearer=owner, payload={"text": " "})
        status, _, revised = await request(
            app, "PATCH", first_url, bearer=owner, payload={"text": " First revised "}
        )
        self.assertEqual((status, revised), (200, {**first, "text": "First revised"}))
        assert isinstance(revised, dict)
        status, _, items = await request(app, "GET", url, bearer=member)
        self.assertEqual((status, items), (200, [revised, second]))
        second_url = f"{url}/{second['id']}"
        await self._status(403, "DELETE", second_url, bearer=owner)
        await self._status(204, "DELETE", second_url, bearer=member)
        await self._status(404, "DELETE", second_url, bearer=member)
        return [revised]

    async def _check_unread_comments(
        self, post_url: str, owner: str, member: str, first: dict, second: dict
    ) -> None:
        comment_url = f"{post_url}/comments"

        async def unread(reader: str) -> str | None:
            code, _, data = await request(app, "GET", post_url, bearer=reader)
            self.assertEqual(code, 200)
            assert isinstance(data, dict)
            return data["unread_comment_id"]

        self.assertEqual(await unread(member), first["id"])
        self.assertEqual(await unread(owner), second["id"])
        code, _, feed = await request(app, "GET", POSTS, bearer=member)
        self.assertEqual(code, 200)
        assert isinstance(feed, dict)
        self.assertEqual(feed["items"][0]["unread_comment_id"], first["id"])

        code, _, later = await request(
            app, "POST", comment_url, bearer=owner, payload={"text": "Arrived later"}
        )
        self.assertEqual(code, 201)
        assert isinstance(later, dict)
        await self._status(
            204, "PUT", f"{comment_url}/{first['id']}/read", bearer=member
        )
        self.assertEqual(await unread(member), later["id"])
        self.assertEqual(await unread(owner), second["id"])
        for _ in range(2):
            await self._status(
                204, "PUT", f"{comment_url}/{later['id']}/read", bearer=member
            )
        self.assertIsNone(await unread(member))
        await self._status(204, "DELETE", f"{comment_url}/{later['id']}", bearer=owner)

    async def _check_restore(
        self, owner: str, member: str, post: dict, removed_url: str, comments: list
    ) -> None:
        post_id = UUID(post["id"])
        url = f"{POSTS}/{post_id}"
        restore = f"{url}/restore"
        trash = f"{PREFIX}/me/deleted-posts"
        await self._status(401, "GET", trash)
        await self._status(404, "POST", restore, bearer=member)
        status, _, theirs = await request(app, "GET", trash, bearer=member)
        self.assertEqual((status, theirs), (200, {"items": []}))
        status, _, deleted_posts = await request(app, "GET", trash, bearer=owner)
        self.assertEqual(status, 200)
        assert isinstance(deleted_posts, dict)
        (item,) = deleted_posts["items"]
        self.assertEqual(
            set(item), {"id", "text", "deleted_at", "restore_until", "photo_count"}
        )
        self.assertEqual((item["id"], item["photo_count"]), (str(post_id), 1))

        responses = await asyncio.gather(
            request(app, "POST", restore, bearer=owner),
            request(app, "POST", restore, bearer=owner),
        )
        self.assertCountEqual([status for status, _, _ in responses], [200, 409])
        for status, _, restored in responses:
            if status == 200:
                self.assertEqual(restored, post)
        await self._status(200, "GET", post["photos"][0]["url"], bearer=member)
        await self._status(404, "GET", removed_url, bearer=owner)
        status, _, restored_comments = await request(
            app, "GET", f"{url}/comments", bearer=member
        )
        self.assertEqual((status, restored_comments), (200, comments))

        await self._status(204, "DELETE", url, bearer=owner)
        async with app.state.session_factory() as session, session.begin():
            await session.execute(
                update(Post)
                .where(Post.id == post_id)
                .values(deleted_at=datetime.now(UTC) - timedelta(days=8))
            )
        status, _, deleted_posts = await request(app, "GET", trash, bearer=owner)
        self.assertEqual((status, deleted_posts), (200, {"items": []}))
        await self._status(410, "POST", restore, bearer=owner)
        await self._status(404, "POST", restore, bearer=member)
        storage = app.state.photo_storage
        (expired_file,) = list(storage.root.iterdir())
        status, _, recent = await request(
            app,
            "POST",
            POSTS,
            bearer=member,
            form=[("photos", png("green"))],
        )
        self.assertEqual(status, 201)
        assert isinstance(recent, dict)
        recent_url = f"{POSTS}/{recent['id']}"
        await self._status(204, "DELETE", recent_url, bearer=member)

        async with app.state.session_factory() as session:
            service = PostsService(PostsRepository(session), storage, session.begin)
            self.assertEqual(await service.purge_expired(), 1)
            self.assertEqual(await service.purge_expired(), 0)
            self.assertIsNone(
                await session.scalar(
                    select(PostComment.id).where(PostComment.post_id == post_id)
                )
            )
        self.assertFalse(expired_file.exists())
        self.assertEqual(len(list(storage.root.iterdir())), 1)
        await self._status(404, "POST", restore, bearer=owner)
        await self._status(200, "POST", f"{recent_url}/restore", bearer=member)
        await self._status(200, "GET", recent["photos"][0]["url"], bearer=owner)

    async def _check_albums(self, owner: str, member: str) -> None:
        albums = f"{PREFIX}/albums"
        status, _, first = await request(
            app, "POST", albums, bearer=member, payload={"name": "Поездка"}
        )
        self.assertEqual(status, 201)
        assert isinstance(first, dict)
        status, _, second = await request(
            app, "POST", albums, bearer=owner, payload={"name": "Праздник"}
        )
        self.assertEqual(status, 201)
        assert isinstance(second, dict)
        for token in (owner, member):
            status, _, items = await request(app, "GET", albums, bearer=token)
            self.assertEqual(
                (status, items),
                (200, [{**first, "cover": None}, {**second, "cover": None}]),
            )

        status, _, post = await request(
            app, "POST", POSTS, bearer=owner, form=[("text", "Album entry")]
        )
        self.assertEqual(status, 201)
        assert isinstance(post, dict)
        post_url = f"{POSTS}/{post['id']}"
        assignment = f"{post_url}/album"
        first_posts = f"{albums}/{first['id']}/posts"
        second_posts = f"{albums}/{second['id']}/posts"

        async def album_ids(url: str, token: str) -> list:
            status, _, page = await request(app, "GET", url, bearer=token)
            self.assertEqual(status, 200)
            assert isinstance(page, dict)
            return [item["id"] for item in page["items"]]

        await self._status(
            403, "PUT", assignment, bearer=member, payload={"album_id": first["id"]}
        )
        await self._status(
            204, "PUT", assignment, bearer=owner, payload={"album_id": first["id"]}
        )
        status, _, data = await request(app, "GET", assignment, bearer=owner)
        self.assertEqual((status, data), (200, {"album_id": first["id"]}))
        self.assertEqual(await album_ids(first_posts, member), [post["id"]])
        await self._status(
            204, "PUT", assignment, bearer=owner, payload={"album_id": second["id"]}
        )
        self.assertEqual(await album_ids(first_posts, owner), [])
        self.assertEqual(await album_ids(second_posts, member), [post["id"]])

        await self._status(204, "DELETE", post_url, bearer=owner)
        self.assertEqual(await album_ids(second_posts, member), [])
        await self._status(404, "GET", assignment, bearer=owner)
        await self._status(200, "POST", f"{post_url}/restore", bearer=owner)
        self.assertEqual(await album_ids(second_posts, member), [post["id"]])

        await self._status(
            204, "PUT", assignment, bearer=owner, payload={"album_id": None}
        )
        self.assertEqual(await album_ids(second_posts, member), [])
        await self._check_album_management(owner, member, second["id"])

    async def _check_album_management(
        self, owner: str, member: str, album_id: str
    ) -> None:
        albums = f"{PREFIX}/albums"
        album_url = f"{albums}/{album_id}"
        posts = []
        for color in ("red", "blue"):
            status, _, post = await request(
                app,
                "POST",
                POSTS,
                bearer=owner,
                form=[("photos", png(color)), ("photos", png("green"))],
            )
            self.assertEqual(status, 201)
            assert isinstance(post, dict)
            posts.append(post)
        post_ids = [post["id"] for post in posts]
        status, _, foreign = await request(
            app,
            "POST",
            POSTS,
            bearer=member,
            form=[("text", "Foreign album candidate")],
        )
        self.assertEqual(status, 201)
        assert isinstance(foreign, dict)
        await self._status(
            403,
            "POST",
            f"{album_url}/posts",
            bearer=owner,
            payload={"post_ids": [post_ids[0], foreign["id"]]},
        )
        status, _, empty = await request(
            app, "GET", f"{album_url}/posts", bearer=member
        )
        self.assertEqual(
            (status, empty),
            (
                200,
                {
                    "items": [],
                    "limit": 20,
                    "offset": 0,
                    "next_offset": None,
                    "previous_offset": None,
                },
            ),
        )

        await self._status(
            204,
            "POST",
            f"{album_url}/posts",
            bearer=owner,
            payload={"post_ids": post_ids},
        )
        status, _, candidates = await request(
            app, "GET", f"{album_url}/candidates", bearer=owner
        )
        self.assertEqual(status, 200)
        assert isinstance(candidates, dict)
        assigned = {
            item["id"]: item["album"]["id"]
            for item in candidates["items"]
            if item["album"] is not None
        }
        self.assertEqual(
            {key: assigned[key] for key in post_ids}, dict.fromkeys(post_ids, album_id)
        )
        self.assertNotIn(foreign["id"], [item["id"] for item in candidates["items"]])
        status, _, page = await request(app, "GET", POSTS, bearer=member)
        self.assertEqual(status, 200)
        assert isinstance(page, dict)
        self.assertEqual(
            {key: page["albums_by_post"][key]["id"] for key in post_ids},
            dict.fromkeys(post_ids, album_id),
        )

        async def album_for(token: str) -> dict:
            status, _, data = await request(app, "GET", albums, bearer=token)
            self.assertEqual(status, 200)
            assert isinstance(data, list)
            return next(album for album in data if album["id"] == album_id)

        older, newer = posts
        first_photo = newer["photos"][0]
        self.assertEqual(
            (await album_for(member))["cover"],
            {
                "post_id": newer["id"],
                "photo_id": first_photo["id"],
            },
        )
        cover_path = f"{album_url}/cover"
        second_photo = newer["photos"][1]
        await self._status(
            401, "PUT", cover_path, payload={"photo_id": second_photo["id"]}
        )
        await self._status(
            204,
            "PUT",
            cover_path,
            bearer=member,
            payload={"photo_id": second_photo["id"]},
        )
        self.assertEqual(
            (await album_for(owner))["cover"],
            {"post_id": newer["id"], "photo_id": second_photo["id"]},
        )
        await self._status(
            204, "PUT", cover_path, bearer=owner, payload={"photo_id": None}
        )
        self.assertEqual(
            (await album_for(member))["cover"],
            {"post_id": newer["id"], "photo_id": first_photo["id"]},
        )
        await self._status(
            204,
            "PUT",
            cover_path,
            bearer=member,
            payload={"photo_id": second_photo["id"]},
        )
        await self._status(204, "DELETE", f"{POSTS}/{newer['id']}", bearer=owner)
        await self._status(
            404,
            "PUT",
            cover_path,
            bearer=member,
            payload={"photo_id": second_photo["id"]},
        )
        self.assertEqual(
            (await album_for(owner))["cover"],
            {
                "post_id": older["id"],
                "photo_id": older["photos"][0]["id"],
            },
        )
        status, _, album_zip = await request(
            app, "GET", f"{album_url}/photos.zip", bearer=member
        )
        self.assertEqual(status, 200)
        assert isinstance(album_zip, bytes)
        with ZipFile(BytesIO(album_zip)) as archive:
            self.assertEqual(
                set(archive.namelist()), {"photo-001.png", "photo-002.png"}
            )
            self.assertEqual(archive.read("photo-001.png"), png("red"))
            self.assertEqual(archive.read("photo-002.png"), png("green"))

        export_url = f"{PREFIX}/export.zip"
        await self._status(403, "GET", export_url, bearer=member)
        status, _, family_zip = await request(app, "GET", export_url, bearer=owner)
        self.assertEqual(status, 200)
        assert isinstance(family_zip, bytes)
        with ZipFile(BytesIO(family_zip)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            records = {record["id"]: record for record in manifest["posts"]}
            self.assertNotIn(newer["id"], records)
            exported = records[older["id"]]
            self.assertEqual(exported["album_id"], album_id)
            photo_paths = [attachment["path"] for attachment in exported["attachments"]]
            self.assertEqual(
                [archive.read(path) for path in photo_paths], [png("red"), png("green")]
            )

        status, _, renamed = await request(
            app, "PATCH", album_url, bearer=member, payload={"name": " Новый альбом "}
        )
        self.assertEqual(
            (status, renamed), (200, {"id": album_id, "name": "Новый альбом"})
        )
        self.assertEqual((await album_for(owner))["name"], "Новый альбом")

        await self._status(401, "DELETE", album_url)
        await self._status(204, "DELETE", album_url, bearer=member)
        await self._status(404, "GET", f"{album_url}/posts", bearer=owner)
        await self._status(200, "GET", f"{POSTS}/{older['id']}", bearer=member)
        await self._status(200, "GET", older["photos"][0]["url"], bearer=member)
        await self._status(200, "POST", f"{POSTS}/{newer['id']}/restore", bearer=owner)
        await self._status(200, "GET", first_photo["url"], bearer=member)
        status, _, assignment = await request(
            app, "GET", f"{POSTS}/{older['id']}/album", bearer=owner
        )
        self.assertEqual((status, assignment), (200, {"album_id": None}))

    async def _check_archive(self, owner: str, member: str) -> None:
        contents = png("purple")
        dated = []
        for date, token in (("2020-07-14", owner), ("2019-10-04", member)):
            status, _, post = await request(
                app,
                "POST",
                POSTS,
                bearer=token,
                form=[("event_date", date), ("photos", contents)],
            )
            self.assertEqual(status, 201)
            assert isinstance(post, dict)
            dated.append(post)
        earlier = dated[1]["photos"][0]
        async with app.state.session_factory() as session, session.begin():
            await session.execute(
                update(PostPhoto)
                .where(PostPhoto.id == UUID(earlier["id"]))
                .values(sha256=None)
            )
        await self._status(401, "GET", f"{POSTS}?archive=true")
        status, _, page = await request(
            app, "GET", f"{POSTS}?archive=true&limit=2&offset=1", bearer=member
        )
        self.assertEqual(status, 200)
        assert isinstance(page, dict)
        self.assertEqual(
            [post["id"] for post in page["items"]], [post["id"] for post in dated]
        )
        self.assertTrue(page["items"][0]["photos"][0]["sha256"])
        self.assertEqual(
            page["items"][0]["photos"][0]["sha256"],
            page["items"][1]["photos"][0]["sha256"],
        )
        async with app.state.session_factory() as session:
            persisted = await session.scalar(
                select(PostPhoto.sha256).where(PostPhoto.id == UUID(earlier["id"]))
            )
        self.assertEqual(persisted, page["items"][1]["photos"][0]["sha256"])
        status, _, month = await request(
            app, "GET", f"{POSTS}?archive=true&archive_month=2019-10", bearer=member
        )
        self.assertEqual(status, 200)
        assert isinstance(month, dict)
        self.assertEqual([post["id"] for post in month["items"]], [dated[1]["id"]])
        await self._status(
            422, "GET", f"{POSTS}?archive=true&archive_month=2019-13", bearer=member
        )
        status, _, feed = await request(app, "GET", f"{POSTS}?limit=2", bearer=owner)
        self.assertEqual(status, 200)
        assert isinstance(feed, dict)
        self.assertEqual(
            [post["id"] for post in feed["items"]],
            [post["id"] for post in reversed(dated)],
        )

        selection_url = f"{PREFIX}/photo-archive/selection.zip"
        selection = {"photo_ids": [earlier["id"]]}
        status, headers, archive = await request(
            app, "POST", selection_url, bearer=owner, payload=selection
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        with ZipFile(BytesIO(archive)) as files:
            self.assertEqual(files.namelist(), ["photo-001.png"])
            self.assertEqual(files.read("photo-001.png"), contents)
        earlier_url = f"{POSTS}/{dated[1]['id']}"
        await self._status(204, "DELETE", earlier_url, bearer=member)
        await self._status(404, "POST", selection_url, bearer=owner, payload=selection)
        await self._status(200, "POST", f"{earlier_url}/restore", bearer=member)

    async def _status(self, expected: int, method: str, path: str, **kwargs) -> None:
        status, _, _ = await request(app, method, path, **kwargs)
        self.assertEqual(status, expected, f"{method} {path}")
