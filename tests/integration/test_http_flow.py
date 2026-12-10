import asyncio
import json
import os
from base64 import urlsafe_b64encode
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from io import BytesIO, StringIO
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from unittest.mock import create_autospec, patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4
from zipfile import ZipFile

from alembic import command
from alembic.config import Config
from sqlalchemy import select, update
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosedError

from app.cli import create_owner
from app.console.accounts import run_accounts_cli
from app.core.db import open_db_engine
from app.core.utils.tokens import hash_token
from app.infrastructure.web_push import WebPushSender
from app.models.post import Post
from app.models.post_comment import PostComment
from app.models.post_photo import PostPhoto
from app.models.session import LoginSession
from app.services.chat_push import ChatPushService
from main import app
from tests.http_helpers import (
    photo_refs,
    png,
    post_photos,
    post_video,
    request,
    serve_test_socket,
)
from tests.integration import DatabaseTestCase, requires_http_integration_database

PREFIX = "/api/v1"
INVITES = f"{PREFIX}/invitations"
POSTS = f"{PREFIX}/posts"
COMMENTS = f"{PREFIX}/comments"
ORIGIN = "https://family.example"
PASSWORD = "disposable-family-ci-password"


@requires_http_integration_database
class FamilyHttpIntegrationTest(DatabaseTestCase):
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
        video = await self._check_video(owner, member)
        await self._check_uploaded_photo_claim(owner, member)
        await self._check_chat(owner, member, video)
        await self._check_chat_downgrade_guard()
        await self._check_live_chat(owner, member)
        await self._check_chat_push(owner, await self._login("member"))

    async def _check_chat_push(self, owner: str, member: str) -> None:
        path = f"{PREFIX}/chat/push"
        messages = f"{PREFIX}/chat/messages"
        provider = "https://fcm.googleapis.com/fcm/send/fixture-only"
        public_key = urlsafe_b64encode(b"\x04" + bytes(64)).decode().rstrip("=")
        auth_key = urlsafe_b64encode(bytes(16)).decode().rstrip("=")
        subscription = {
            "endpoint": provider,
            "keys": {"auth": auth_key, "p256dh": public_key},
        }
        sender = create_autospec(WebPushSender, instance=True)
        sender.send.return_value = True
        push = ChatPushService(app.state.session_factory, sender, public_key)

        async def send(
            author: str, payload: dict | None = None, status: int = 201
        ) -> None:
            await self._status(
                status,
                "POST",
                messages,
                bearer=author,
                payload=payload
                or {
                    "id": str(uuid4()),
                    "text": "В сообщение для push не передавать",
                },
            )

        with patch.dict(app.state._state, {"chat_push": push}):
            await self._status(401, "GET", path)
            pre = await request(app, "GET", path, bearer=member)
            self.assertEqual(pre[2], {"public_key": public_key, "subscribed": False})
            await self._status(
                422,
                "PUT",
                path,
                bearer=member,
                payload={
                    **subscription,
                    "endpoint": "https://family.example/not-a-push-provider",
                },
            )
            await self._status(204, "PUT", path, bearer=member, payload=subscription)
            own = await request(app, "GET", path, bearer=owner)
            self.assertEqual(own[2], {"public_key": public_key, "subscribed": False})

            await self._status(
                204, "PUT", path + "/presence", bearer=member, payload={"visible": True}
            )
            await send(owner)
            sender.send.assert_not_called()

            await self._status(
                204,
                "PUT",
                path + "/presence",
                bearer=member,
                payload={"visible": False},
            )
            await send(member)
            sender.send.assert_not_called()
            payload = {"id": str(uuid4()), "text": "Не передавать провайдеру"}
            await send(owner, payload)
            await send(owner, payload, status=200)
            sender.send.assert_called_once_with(provider, public_key, auth_key)

            sender.reset_mock()
            await self._status(204, "DELETE", path, bearer=owner)
            await send(owner)
            sender.send.assert_called_once_with(provider, public_key, auth_key)

            sender.reset_mock()
            await self._status(204, "DELETE", path, bearer=member)
            await send(owner)
            sender.send.assert_not_called()

    async def _check_chat(self, owner: str, member: str, video: bytes) -> None:
        chat = f"{PREFIX}/chat"
        messages = f"{chat}/messages"
        await self._status(401, "GET", messages)
        await self._status(
            401, "POST", messages, payload={"id": str(uuid4()), "text": "Privado"}
        )

        async def send_and_assert(payload: dict, expected: int, bearer: str) -> dict:
            status, _, data = await request(
                app, "POST", messages, bearer=bearer, payload=payload
            )
            self.assertEqual(status, expected)
            assert isinstance(data, dict)
            return data

        status, _, uploaded = await request(
            app, "POST", f"{PREFIX}/photos", bearer=owner, form=[("file", png("blue"))]
        )
        self.assertEqual(status, 201)
        first = {
            "id": str(uuid4()),
            "text": "К озеру?",
            "attachments": photo_refs(uploaded["photo_id"]),
        }
        await self._status(404, "POST", messages, bearer=member, payload=first)
        responses = await asyncio.gather(
            *(
                request(app, "POST", messages, bearer=owner, payload=first)
                for _ in range(2)
            )
        )
        self.assertEqual(sorted(row[0] for row in responses), [200, 201])
        sent = next(body for status, _, body in responses if status == 201)
        self.assertEqual(sent["id"], first["id"])
        photo_url = sent["attachments"][0]["url"]
        await self._status(401, "GET", photo_url)
        await self._status(200, "GET", photo_url, bearer=member)
        await self._status(409, "POST", messages, bearer=member, payload=first)

        reply = await send_and_assert(
            {"id": str(uuid4()), "reply_to_id": sent["id"], "text": "Да"}, 201, member
        )
        self.assertEqual(reply["reply"]["text"], "К озеру?")
        status, headers, opening = await request(
            app, "GET", f"{messages}?limit=1", bearer=member
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertEqual([item["id"] for item in opening["items"]], [sent["id"]])
        status, _, newer = await request(
            app,
            "GET",
            f"{messages}?after={opening['newer_cursor']}&limit=1",
            bearer=member,
        )
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in newer["items"]], [reply["id"]])
        status, _, older = await request(
            app,
            "GET",
            f"{messages}?before={newer['older_cursor']}&limit=1",
            bearer=member,
        )
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in older["items"]], [sent["id"]])
        status, _, state = await request(app, "GET", chat, bearer=member)
        self.assertEqual(status, 200)
        self.assertEqual(state["unread_count"], 1)
        self.assertEqual(state["first_unread_id"], sent["id"])
        later = await send_and_assert(
            {"id": str(uuid4()), "text": "В девять"}, 201, owner
        )
        status, _, tail = await request(
            app, "GET", f"{messages}?after={reply['position']}", bearer=member
        )
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in tail["items"]], [later["id"]])
        status, _, state = await request(app, "GET", chat, bearer=member)
        self.assertEqual(status, 200)
        self.assertEqual(state["unread_count"], 2)

        await self._status(
            404,
            "PUT",
            f"{chat}/read",
            bearer=member,
            payload={"through_message_id": reply["id"]},
        )
        for boundary, expected_position, count in (
            (sent, sent["position"], 1),
            (later, later["position"], 0),
            (sent, later["position"], 0),
        ):
            status, _, read = await request(
                app,
                "PUT",
                f"{chat}/read",
                bearer=member,
                payload={"through_message_id": boundary["id"]},
            )
            self.assertEqual(status, 200)
            self.assertEqual(read["own_read_position"], expected_position)
            self.assertEqual(read["unread_count"], count)

        await self._status(204, "DELETE", f"{messages}/{later['id']}", bearer=owner)

        message = f"{messages}/{sent['id']}"
        await self._status(
            403, "PATCH", message, bearer=member, payload={"text": "Чужое"}
        )
        await self._status(403, "DELETE", message, bearer=member)
        await self._status(
            404,
            "PATCH",
            message,
            bearer=owner,
            payload={
                "text": "Не должно сохраниться",
                "attachments": photo_refs(uuid4()),
            },
        )
        status, _, history = await request(app, "GET", messages, bearer=member)
        self.assertEqual(status, 200)
        self.assertEqual(history["items"][0]["text"], "К озеру?")
        self.assertEqual(history["items"][0]["attachments"][0]["url"], photo_url)

        status, _, replacement = await request(
            app, "POST", f"{PREFIX}/photos", bearer=owner, form=[("file", png("green"))]
        )
        self.assertEqual(status, 201)
        replacement_ref = photo_refs(replacement["photo_id"])[0]
        status, _, edited = await request(
            app,
            "PATCH",
            message,
            bearer=owner,
            payload={"attachments": [replacement_ref, first["attachments"][0]]},
        )
        self.assertEqual(status, 200)
        self.assertIsNotNone(edited["edited_at"])
        self.assertEqual(
            [item["id"] for item in edited["attachments"]],
            [replacement["photo_id"], uploaded["photo_id"]],
        )
        new_url = edited["attachments"][0]["url"]
        await self._status(200, "GET", new_url, bearer=member)
        await self._status(
            200,
            "PATCH",
            message,
            bearer=owner,
            payload={"attachments": [replacement_ref]},
        )
        await self._status(404, "GET", photo_url, bearer=owner)
        await self._status(404, "GET", photo_url, bearer=member)

        status, _, staged_video = await request(
            app, "POST", f"{PREFIX}/videos", bearer=owner, form=[("file", video)]
        )
        self.assertEqual(status, 201)
        status, _, edited_video = await request(
            app,
            "PATCH",
            message,
            bearer=owner,
            payload={
                "attachments": [{"type": "video", "id": staged_video["video_id"]}]
            },
        )
        self.assertEqual(status, 200)
        video_url = edited_video["attachments"][0]["url"]
        status, _, content = await request(app, "GET", video_url, bearer=member)
        self.assertEqual((status, content), (200, video))
        await self._status(404, "GET", new_url, bearer=member)

        await self._status(204, "DELETE", message, bearer=owner)
        await self._status(404, "GET", video_url, bearer=member)
        await self._status(404, "POST", messages, bearer=owner, payload=first)
        status, _, history = await request(app, "GET", messages, bearer=member)
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in history["items"]], [reply["id"]])
        self.assertEqual(history["items"][0]["reply"]["id"], sent["id"])
        self.assertTrue(history["items"][0]["reply"]["deleted"])
        self.assertIsNone(history["items"][0]["reply"]["text"])

    async def _check_chat_downgrade_guard(self) -> None:
        def downgrade(connection: Connection) -> None:
            config = Config(
                toml_file=Path(__file__).resolve().parents[2] / "pyproject.toml",
                attributes={"connection": connection},
            )
            command.downgrade(config, "6f91b32eac04")

        async with open_db_engine() as engine, engine.connect() as connection:
            with self.assertRaisesRegex(DBAPIError, "chat history exists"):
                await connection.run_sync(downgrade)

    async def _check_live_chat(self, owner: str, member: str) -> None:
        async with serve_test_socket(app) as address:
            await self._exercise_live_chat(address, owner, member)

    async def _exercise_live_chat(self, loopback: str, owner: str, member: str) -> None:
        endpoint = f"ws://{loopback}{PREFIX}/chat/ws"
        messages = f"{PREFIX}/chat/messages"
        auth = json.dumps({"type": "auth", "token": member})
        signal = {"type": "chat.changed"}
        async with connect(endpoint, origin=f"http://{loopback}", proxy=None) as ws:
            await ws.send(auth)
            self.assertEqual(json.loads(await asyncio.wait_for(ws.recv(), 5)), signal)
            status, _, first = await request(
                app,
                "POST",
                messages,
                bearer=owner,
                payload={"id": str(uuid4()), "text": "Старый текст"},
            )
            self.assertEqual(status, 201)
            self.assertEqual(json.loads(await asyncio.wait_for(ws.recv(), 5)), signal)
            removed_id = uuid4()
            await self._status(
                201,
                "POST",
                messages,
                bearer=owner,
                payload={"id": str(removed_id), "text": "Удаляемое сообщение"},
            )
            self.assertEqual(json.loads(await asyncio.wait_for(ws.recv(), 5)), signal)

        await self._status(204, "DELETE", f"{messages}/{removed_id}", bearer=owner)
        await self._status(
            200,
            "PATCH",
            f"{messages}/{first['id']}",
            bearer=owner,
            payload={"text": "Правка без соединения"},
        )
        await self._status(
            201,
            "POST",
            messages,
            bearer=owner,
            payload={"id": str(uuid4()), "text": "Новое без соединения"},
        )

        async with connect(endpoint, origin=f"http://{loopback}", proxy=None) as ws:
            await ws.send(auth)
            self.assertEqual(json.loads(await asyncio.wait_for(ws.recv(), 5)), signal)
            status, _, history = await request(
                app,
                "GET",
                f"{messages}?after={first['position'] - 1}",
                bearer=member,
            )
            self.assertEqual(status, 200)
            self.assertEqual(
                [item["text"] for item in history["items"]],
                ["Правка без соединения", "Новое без соединения"],
            )
            await self._status(204, "POST", f"{PREFIX}/auth/logout", bearer=member)
            with self.assertRaises(ConnectionClosedError) as error:
                await asyncio.wait_for(ws.recv(), 5)
            received = error.exception.rcvd
            assert received is not None
            self.assertEqual(received.code, 1008)

    async def _check_uploaded_photo_claim(self, owner: str, member: str) -> None:
        original = png("blue")
        status, _, uploaded = await request(
            app, "POST", f"{PREFIX}/photos", bearer=owner, form=[("file", original)]
        )
        self.assertEqual(status, 201)
        staged_url = f"{PREFIX}/photos/{uploaded['photo_id']}"
        photo_ids = [uploaded["photo_id"]]
        payload = {"attachments": [{"type": "photo", "id": photo_ids[0]}]}
        await self._status(404, "GET", staged_url, bearer=member)
        await self._status(404, "POST", POSTS, bearer=member, payload=payload)
        await self._status(
            422,
            "POST",
            POSTS,
            bearer=owner,
            payload={"attachments": photo_refs(*photo_ids * 2)},
        )
        self.assertEqual(
            (await request(app, "GET", staged_url, bearer=owner))[2], original
        )

        status, _, text_post = await request(
            app, "POST", POSTS, bearer=owner, payload={"text": "Photo rollback check"}
        )
        self.assertEqual(status, 201)
        text_post_url = f"{POSTS}/{text_post['id']}"
        await self._status(
            404,
            "PATCH",
            text_post_url,
            bearer=owner,
            payload={
                "attachments": [
                    *payload["attachments"],
                    {"type": "video", "id": str(uuid4())},
                ]
            },
        )
        self.assertEqual(
            (await request(app, "GET", staged_url, bearer=owner))[2], original
        )
        self.assertEqual(
            post_photos((await request(app, "GET", text_post_url, bearer=owner))[2]), []
        )

        results = await asyncio.gather(
            *(
                request(app, "POST", POSTS, bearer=owner, payload=payload)
                for _ in range(2)
            )
        )
        self.assertEqual(sorted(status for status, _, _ in results), [201, 404])
        created = next(data for status, _, data in results if status == 201)
        self.assertEqual(
            (await request(app, "GET", staged_url, bearer=member))[2], original
        )
        self.assertEqual(post_photos(created)[0]["url"], staged_url)
        zip_url = f"{PREFIX}/photos/zip"
        source = {"post_id": created["id"]}
        status, _, zip_body = await request(
            app, "POST", zip_url, bearer=member, payload=source
        )
        self.assertEqual(status, 200)
        with ZipFile(BytesIO(zip_body)) as archive:
            self.assertEqual(archive.read("photo-01.png"), original)
        await self._status(204, "DELETE", f"{POSTS}/{created['id']}", bearer=owner)
        await self._status(404, "GET", staged_url, bearer=member)
        await self._status(404, "POST", zip_url, bearer=member, payload=source)

    async def _check_video(self, owner: str, member: str) -> bytes:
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

        status, _, uploaded = await request(
            app, "POST", f"{PREFIX}/videos", bearer=owner, form=[("file", original)]
        )
        self.assertEqual(status, 201)
        assert isinstance(uploaded, dict)
        payload = {"attachments": [{"type": "video", "id": uploaded["video_id"]}]}
        staged_url = f"{PREFIX}/videos/{uploaded['video_id']}"
        await self._status(404, "GET", staged_url, bearer=member)
        await self._status(404, "POST", POSTS, bearer=member, payload=payload)
        status, _, post = await request(
            app, "POST", POSTS, bearer=owner, payload=payload
        )
        await self._status(404, "POST", POSTS, bearer=owner, payload=payload)
        self.assertEqual(status, 201)
        assert isinstance(post, dict)
        item = post_video(post)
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
        status, _, video = await request(app, "GET", url, bearer=member)
        self.assertEqual((status, video), (200, original))

        status, _, data = await request(
            app, "GET", f"{PREFIX}/export.zip", bearer=owner
        )
        self.assertEqual(status, 200)
        assert isinstance(data, bytes)
        with ZipFile(BytesIO(data)) as archive:
            self.assertEqual(archive.read(f"posts/{post['id']}/video.mp4"), original)
        video_path = app.state.media_storage.path(UUID(item["id"]))
        await self._status(204, "DELETE", post_url, bearer=owner)
        await self._status(404, "GET", url, bearer=member)
        self.assertFalse(video_path.exists())
        return original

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
        self.assertIn(
            b"no-store",
            map(bytes.strip, headers.get(b"cache-control", b"").split(b",")),
        )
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

    async def _uploaded_photos(self, token: str, *files: bytes) -> list[dict[str, str]]:
        ids = []
        for contents in files:
            status, _, photo = await request(
                app, "POST", f"{PREFIX}/photos", bearer=token, form=[("file", contents)]
            )
            self.assertEqual(status, 201)
            ids.append(photo["photo_id"])
        return photo_refs(*ids)

    async def _check_posts(self, owner: str, owner_id: str, member: str) -> None:
        red, blue = png("red"), png("blue")
        status, _, initial = await request(
            app,
            "POST",
            POSTS,
            bearer=owner,
            payload={
                "text": "caption",
                "attachments": await self._uploaded_photos(owner, red, blue),
            },
        )
        self.assertEqual(status, 201)
        assert isinstance(initial, dict)
        self.assertEqual(initial["author_id"], owner_id)
        post_url = f"{POSTS}/{initial['id']}"
        await self._check_favorites(post_url, owner, member)
        await self._check_comments(post_url, owner, member)
        first, second = post_photos(initial)
        await self._status(401, "GET", first["url"])
        status, headers, data = await request(app, "GET", first["url"], bearer=member)
        self.assertEqual((status, data), (200, red))
        self.assertEqual(headers.get(b"content-type"), b"image/png")
        self.assertEqual(headers.get(b"cache-control"), b"private, no-store")
        await self._status(
            403, "PATCH", post_url, bearer=member, payload={"text": "denied"}
        )
        await self._status(403, "DELETE", post_url, bearer=member)

        status, _, before_edit = await request(app, "GET", post_url, bearer=member)
        self.assertEqual(status, 200)
        await self._status(
            404,
            "PATCH",
            post_url,
            bearer=owner,
            payload={"text": "must roll back", "attachments": photo_refs(uuid4())},
        )
        status, _, unchanged = await request(app, "GET", post_url, bearer=member)
        self.assertEqual((status, unchanged), (200, before_edit))

        status, _, edited = await request(
            app,
            "PATCH",
            post_url,
            bearer=owner,
            payload={"text": "", "attachments": photo_refs(second["id"])},
        )
        self.assertEqual(status, 200)
        assert isinstance(edited, dict)
        self.assertIsNone(edited["text"])
        self.assertEqual(post_photos(edited), [{**second, "position": 1}])
        await self._status(404, "GET", first["url"], bearer=owner)
        self.assertIn("album_id", edited)
        self.assertIn("comment_ids", edited)
        feed_item = edited.copy()
        del feed_item["album_id"], feed_item["comment_ids"]

        await self._status(
            201, "POST", POSTS, bearer=member, payload={"text": "by member"}
        )
        status, _, feed = await request(
            app, "GET", f"{POSTS}?limit=1&offset=1", bearer=member
        )
        self.assertEqual(
            (status, feed),
            (
                200,
                {
                    "items": [{**feed_item, "is_new": True}],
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
            await self._status(
                404, "GET", f"{COMMENTS}?post_id={initial['id']}", bearer=token
            )
        await self._status(
            404,
            "POST",
            COMMENTS,
            bearer=member,
            payload={
                "post_id": initial["id"],
                "text": "Cannot comment on a hidden post",
            },
        )
        status, _, remaining = await request(app, "GET", POSTS, bearer=owner)
        self.assertEqual(status, 200)
        assert isinstance(remaining, dict)
        self.assertEqual([post["text"] for post in remaining["items"]], ["by member"])
        await self._status(
            404, "PUT", f"{post_url}/pin", bearer=member, payload={"enabled": True}
        )
        post_id = UUID(initial["id"])
        async with app.state.session_factory() as session:
            self.assertIsNone(await session.get(Post, post_id))
            self.assertIsNone(
                await session.scalar(
                    select(PostComment.id).where(PostComment.post_id == post_id)
                )
            )
            self.assertIsNone(
                await session.scalar(
                    select(PostPhoto.id).where(PostPhoto.post_id == post_id)
                )
            )
        await self._status(404, "POST", f"{post_url}/restore", bearer=owner)
        await self._status(404, "GET", f"{PREFIX}/me/deleted-posts", bearer=owner)

    async def _check_pin(self, first_url: str, owner: str, member: str) -> None:
        async def feed(token: str, query: str = "") -> list[dict]:
            status, _, data = await request(app, "GET", POSTS + query, bearer=token)
            self.assertEqual(status, 200)
            assert isinstance(data, dict)
            return data["items"]

        first_id = first_url.rsplit("/", 1)[-1]
        second_id = (await feed(owner))[0]["id"]
        second_url = f"{POSTS}/{second_id}/pin"
        await self._status(401, "PUT", f"{first_url}/pin", payload={"enabled": True})
        await self._status(
            204, "PUT", f"{first_url}/pin", bearer=member, payload={"enabled": True}
        )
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

        await self._status(
            204, "PUT", second_url, bearer=owner, payload={"enabled": True}
        )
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
        await self._status(
            204, "PUT", f"{first_url}/pin", bearer=member, payload={"enabled": False}
        )
        self.assertTrue((await feed(member))[0]["pinned"])
        await self._status(
            204, "PUT", second_url, bearer=member, payload={"enabled": False}
        )
        self.assertFalse(any(item["pinned"] for item in await feed(owner)))
        await self._status(
            204, "PUT", f"{first_url}/pin", bearer=owner, payload={"enabled": True}
        )

    async def _check_favorites(self, post_url: str, owner: str, member: str) -> None:
        post_id = post_url.rsplit("/", 1)[-1]
        favorites = f"{PREFIX}/me/favorites"
        target = f"{favorites}/{post_id}"
        for _ in range(2):
            await self._status(
                204, "PUT", target, bearer=member, payload={"saved": True}
            )
        for token, saved in ((owner, False), (member, True)):
            status, _, detail = await request(app, "GET", post_url, bearer=token)
            self.assertEqual(status, 200)
            assert isinstance(detail, dict)
            self.assertIs(detail["is_favorite"], saved)
            status, _, feed = await request(app, "GET", POSTS, bearer=token)
            self.assertEqual(status, 200)
            assert isinstance(feed, dict)
            item = next(item for item in feed["items"] if item["id"] == post_id)
            self.assertIs(item["is_favorite"], saved)

        status, _, page = await request(app, "GET", favorites, bearer=member)
        self.assertEqual(status, 200)
        assert isinstance(page, dict)
        self.assertEqual(
            [(item["id"], item["is_favorite"]) for item in page["items"]],
            [(post_id, True)],
        )
        await self._status(204, "PUT", target, bearer=member, payload={"saved": False})
        status, _, page = await request(app, "GET", favorites, bearer=member)
        self.assertEqual(status, 200)
        assert isinstance(page, dict)
        self.assertEqual(page["items"], [])

    async def _check_comments(self, post_url: str, owner: str, member: str) -> None:
        post_id = post_url.rsplit("/", 1)[-1]
        list_url = f"{COMMENTS}?post_id={post_id}"
        await self._status(401, "GET", list_url)
        await self._status(
            401, "POST", COMMENTS, payload={"post_id": post_id, "text": "private"}
        )
        for text in ("   ", "a" * 1001, "bad\x00text"):
            await self._status(
                422,
                "POST",
                COMMENTS,
                bearer=member,
                payload={"post_id": post_id, "text": text},
            )
        status, _, first = await request(
            app,
            "POST",
            COMMENTS,
            bearer=owner,
            payload={"post_id": post_id, "text": " First "},
        )
        self.assertEqual(status, 201)
        assert isinstance(first, dict)
        self.assertEqual(first["text"], "First")
        status, _, second = await request(
            app,
            "POST",
            COMMENTS,
            bearer=member,
            payload={"post_id": post_id, "text": "Second"},
        )
        self.assertEqual(status, 201)
        assert isinstance(second, dict)
        self.assertNotEqual(first["author_id"], second["author_id"])
        for token in (owner, member):
            status, headers, items = await request(app, "GET", list_url, bearer=token)
            self.assertEqual(status, 200)
            assert isinstance(items, dict)
            self.assertEqual(items["items"], [first, second])
            self.assertEqual(headers.get(b"cache-control"), b"private, no-store")
        status, _, detail = await request(app, "GET", post_url, bearer=member)
        self.assertEqual(status, 200)
        assert isinstance(detail, dict)
        self.assertEqual(detail["comment_ids"], [first["id"], second["id"]])
        await self._check_unread_comments(post_url, owner, member, first, second)
        first_url = f"{COMMENTS}/{first['id']}"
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
        status, _, items = await request(app, "GET", list_url, bearer=member)
        self.assertEqual(status, 200)
        assert isinstance(items, dict)
        self.assertEqual(items["items"], [revised, second])
        second_url = f"{COMMENTS}/{second['id']}"
        await self._status(403, "DELETE", second_url, bearer=owner)
        await self._status(204, "DELETE", second_url, bearer=member)
        await self._status(404, "DELETE", second_url, bearer=member)
        status, _, detail = await request(app, "GET", post_url, bearer=owner)
        self.assertEqual(status, 200)
        assert isinstance(detail, dict)
        self.assertEqual(detail["comment_ids"], [first["id"]])

    async def _check_unread_comments(
        self, post_url: str, owner: str, member: str, first: dict, second: dict
    ) -> None:
        post_id = post_url.rsplit("/", 1)[-1]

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
        self.assertNotIn("comment_ids", feed["items"][0])

        code, _, later = await request(
            app,
            "POST",
            COMMENTS,
            bearer=owner,
            payload={"post_id": post_id, "text": "Arrived later"},
        )
        self.assertEqual(code, 201)
        assert isinstance(later, dict)
        await self._status(204, "PUT", f"{COMMENTS}/{first['id']}/read", bearer=member)
        self.assertEqual(await unread(member), later["id"])
        self.assertEqual(await unread(owner), second["id"])
        for _ in range(2):
            await self._status(
                204, "PUT", f"{COMMENTS}/{later['id']}/read", bearer=member
            )
        self.assertIsNone(await unread(member))
        await self._status(204, "DELETE", f"{COMMENTS}/{later['id']}", bearer=owner)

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
            app, "POST", POSTS, bearer=owner, payload={"text": "Album entry"}
        )
        self.assertEqual(status, 201)
        assert isinstance(post, dict)
        post_url = f"{POSTS}/{post['id']}"
        first_posts = f"{albums}/{first['id']}/posts"
        second_posts = f"{albums}/{second['id']}/posts"

        async def album_ids(url: str, token: str) -> list:
            status, _, page = await request(app, "GET", url, bearer=token)
            self.assertEqual(status, 200)
            assert isinstance(page, dict)
            return [item["id"] for item in page["items"]]

        await self._status(
            403, "PATCH", post_url, bearer=member, payload={"album_id": first["id"]}
        )
        await self._status(
            200, "PATCH", post_url, bearer=owner, payload={"album_id": first["id"]}
        )
        status, _, data = await request(app, "GET", post_url, bearer=member)
        assert isinstance(data, dict)
        self.assertEqual((status, data["album_id"]), (200, first["id"]))
        self.assertEqual(await album_ids(first_posts, member), [post["id"]])
        await self._status(
            404,
            "PATCH",
            post_url,
            bearer=owner,
            payload={"album_id": second["id"], "attachments": photo_refs(uuid4())},
        )
        self.assertEqual(await album_ids(first_posts, member), [post["id"]])
        self.assertEqual(await album_ids(second_posts, member), [])
        await self._status(
            200, "PATCH", post_url, bearer=owner, payload={"album_id": second["id"]}
        )
        self.assertEqual(await album_ids(first_posts, owner), [])
        self.assertEqual(await album_ids(second_posts, member), [post["id"]])

        await self._status(
            200, "PATCH", post_url, bearer=owner, payload={"album_id": None}
        )
        self.assertEqual(await album_ids(second_posts, member), [])
        await self._status(
            200, "PATCH", post_url, bearer=owner, payload={"album_id": second["id"]}
        )
        await self._status(204, "DELETE", post_url, bearer=owner)
        self.assertEqual(await album_ids(second_posts, member), [])
        await self._status(404, "GET", post_url, bearer=owner)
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
                payload={
                    "attachments": await self._uploaded_photos(
                        owner, png(color), png("green")
                    )
                },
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
            payload={"text": "Post by the other member"},
        )
        self.assertEqual(status, 201)
        assert isinstance(foreign, dict)
        await self._status(
            403,
            "PATCH",
            f"{POSTS}/{foreign['id']}",
            bearer=owner,
            payload={"album_id": album_id},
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

        for post_id in post_ids:
            await self._status(
                200,
                "PATCH",
                f"{POSTS}/{post_id}",
                bearer=owner,
                payload={"album_id": album_id},
            )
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
        first_photo = post_photos(newer)[0]
        self.assertEqual(
            (await album_for(member))["cover"],
            {
                "post_id": newer["id"],
                "photo_id": first_photo["id"],
            },
        )
        second_photo = post_photos(newer)[1]
        await self._status(
            401, "PATCH", album_url, payload={"cover_photo_id": second_photo["id"]}
        )
        await self._status(
            200,
            "PATCH",
            album_url,
            bearer=member,
            payload={"name": "Выбранная обложка", "cover_photo_id": second_photo["id"]},
        )
        self.assertEqual(
            (await album_for(owner))["cover"],
            {"post_id": newer["id"], "photo_id": second_photo["id"]},
        )
        newer_url = f"{POSTS}/{newer['id']}"
        await self._status(
            200, "PATCH", newer_url, bearer=owner, payload={"album_id": album_id}
        )
        self.assertEqual(
            (await album_for(owner))["cover"]["photo_id"], second_photo["id"]
        )

        status, _, other = await request(
            app, "POST", albums, bearer=owner, payload={"name": "Для перемещения"}
        )
        self.assertEqual(status, 201)
        assert isinstance(other, dict)
        for destination in (other["id"], None):
            await self._status(
                200,
                "PATCH",
                album_url,
                bearer=owner,
                payload={"cover_photo_id": second_photo["id"]},
            )
            for target in (destination, album_id):
                await self._status(
                    200, "PATCH", newer_url, bearer=owner, payload={"album_id": target}
                )
            self.assertEqual(
                (await album_for(owner))["cover"]["photo_id"], first_photo["id"]
            )
        await self._status(204, "DELETE", f"{albums}/{other['id']}", bearer=owner)

        older_photo = post_photos(older)[1]
        await self._status(
            200,
            "PATCH",
            album_url,
            bearer=owner,
            payload={"cover_photo_id": older_photo["id"]},
        )
        await self._status(
            200, "PATCH", newer_url, bearer=owner, payload={"album_id": None}
        )
        self.assertEqual(
            (await album_for(owner))["cover"]["photo_id"], older_photo["id"]
        )
        await self._status(
            200, "PATCH", newer_url, bearer=owner, payload={"album_id": album_id}
        )
        await self._status(
            200, "PATCH", album_url, bearer=owner, payload={"cover_photo_id": None}
        )
        self.assertEqual(
            (await album_for(member))["cover"],
            {"post_id": newer["id"], "photo_id": first_photo["id"]},
        )
        await self._status(
            200,
            "PATCH",
            album_url,
            bearer=member,
            payload={"cover_photo_id": second_photo["id"]},
        )
        await self._status(204, "DELETE", f"{POSTS}/{newer['id']}", bearer=owner)
        await self._status(
            404,
            "PATCH",
            album_url,
            bearer=member,
            payload={
                "name": "Не должно сохраниться",
                "cover_photo_id": second_photo["id"],
            },
        )
        self.assertEqual((await album_for(owner))["name"], "Выбранная обложка")
        self.assertEqual(
            (await album_for(owner))["cover"],
            {
                "post_id": older["id"],
                "photo_id": post_photos(older)[0]["id"],
            },
        )
        status, _, album_zip = await request(
            app,
            "POST",
            f"{PREFIX}/photos/zip",
            bearer=member,
            payload={"album_id": album_id},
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
        await self._status(200, "GET", post_photos(older)[0]["url"], bearer=member)
        await self._status(404, "GET", first_photo["url"], bearer=member)
        status, _, assignment = await request(
            app, "GET", f"{POSTS}/{older['id']}", bearer=owner
        )
        assert isinstance(assignment, dict)
        self.assertEqual((status, assignment["album_id"]), (200, None))

    async def _check_archive(self, owner: str, member: str) -> None:
        contents = png("purple")
        dated = []
        for date, token in (("2020-07-14", owner), ("2019-10-04", member)):
            status, _, post = await request(
                app,
                "POST",
                POSTS,
                bearer=token,
                payload={
                    "event_date": date,
                    "attachments": await self._uploaded_photos(token, contents),
                },
            )
            self.assertEqual(status, 201)
            assert isinstance(post, dict)
            dated.append(post)
        earlier = post_photos(dated[1])[0]
        async with app.state.session_factory() as session, session.begin():
            await session.execute(
                update(PostPhoto)
                .where(PostPhoto.id == UUID(earlier["id"]))
                .values(sha256=None)
            )
        await self._status(401, "GET", f"{PREFIX}/photo-archive")
        status, _, page = await request(
            app, "GET", f"{PREFIX}/photo-archive?limit=1", bearer=member
        )
        self.assertEqual(status, 200)
        assert isinstance(page, dict)
        self.assertEqual([post["id"] for post in page["items"]], [dated[0]["id"]])
        self.assertEqual(page["next_offset"], 1)
        status, _, next_page = await request(
            app,
            "GET",
            f"{PREFIX}/photo-archive?limit=1&offset={page['next_offset']}",
            bearer=member,
        )
        self.assertEqual(status, 200)
        assert isinstance(next_page, dict)
        self.assertEqual([post["id"] for post in next_page["items"]], [dated[1]["id"]])
        self.assertIsNone(next_page["next_offset"])
        first_digest = post_photos(page["items"][0])[0]["sha256"]
        second_digest = post_photos(next_page["items"][0])[0]["sha256"]
        self.assertTrue(first_digest)
        self.assertEqual(first_digest, second_digest)
        async with app.state.session_factory() as session:
            persisted = await session.scalar(
                select(PostPhoto.sha256).where(PostPhoto.id == UUID(earlier["id"]))
            )
        self.assertEqual(persisted, second_digest)
        status, _, month = await request(
            app, "GET", f"{PREFIX}/photo-archive?month=2019-10", bearer=member
        )
        self.assertEqual(status, 200)
        assert isinstance(month, dict)
        self.assertEqual([post["id"] for post in month["items"]], [dated[1]["id"]])
        await self._status(
            422, "GET", f"{PREFIX}/photo-archive?month=2019-13", bearer=member
        )
        status, _, feed = await request(app, "GET", f"{POSTS}?limit=2", bearer=owner)
        self.assertEqual(status, 200)
        assert isinstance(feed, dict)
        self.assertEqual(
            [post["id"] for post in feed["items"]],
            [post["id"] for post in reversed(dated)],
        )

        selection_url = f"{PREFIX}/photos/zip"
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

    async def _status(self, expected: int, method: str, path: str, **kwargs) -> None:
        status, _, _ = await request(app, method, path, **kwargs)
        self.assertEqual(status, expected, f"{method} {path}")
