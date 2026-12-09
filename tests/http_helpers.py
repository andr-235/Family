from io import BytesIO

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
    if response.headers.get("content-type", "").startswith("application/json"):
        content = response.json()
    return response.status_code, dict(response.headers.raw), content


def png(color: str = "red") -> bytes:
    data = BytesIO()
    with Image.new("RGB", (4, 4), color) as image:
        image.save(data, format="PNG")
    return data.getvalue()
