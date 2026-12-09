from io import BytesIO
from uuid import UUID

from httpx import ASGITransport, AsyncClient
from PIL import Image


async def request(
    app,
    method,
    path,
    *,
    payload=None,
    raw_body: bytes | None = None,
    bearer: str | None = None,
    form: list[tuple[str, str | bytes]] | None = None,
    extra_headers: tuple[tuple[bytes, bytes], ...] = (),
):
    headers = list(extra_headers)
    if bearer is not None:
        headers.append((b"authorization", b"Bearer " + bearer.encode()))
    if raw_body is not None:
        headers.append((b"content-type", b"application/octet-stream"))

    # One ordered list preserves duplicate names and interleaved field/file parts.
    files = (
        [
            (
                name,
                ("fake.txt", value, "text/plain")
                if isinstance(value, bytes)
                else (None, value),
            )
            for name, value in form
        ]
        if form is not None
        else None
    )

    async with AsyncClient(
        transport=ASGITransport(app=app, client=("127.0.0.1", 1)),
        base_url="http://localhost:8000",
    ) as client:
        response = await client.request(
            method,
            path,
            headers=headers,
            json=payload,
            content=raw_body,
            files=files,
        )

    content = response.content or None
    if response.status_code != 204 and response.headers.get(
        "content-type", ""
    ).startswith("application/json"):
        content = response.json()
    return response.status_code, dict(response.headers.raw), content


def png(color: str = "red") -> bytes:
    data = BytesIO()
    with Image.new("RGB", (4, 4), color) as image:
        image.save(data, format="PNG")
    return data.getvalue()


def post_photos(post):
    return [entry["photo"] for entry in post["attachments"] if entry["type"] == "photo"]


def post_video(post):
    return next(
        (entry["video"] for entry in post["attachments"] if entry["type"] == "video"),
        None,
    )


def photo_refs(*ids: str | UUID) -> list[dict[str, str]]:
    return [{"type": "photo", "id": str(photo_id)} for photo_id in ids]
