import json
from io import BytesIO

from PIL import Image


async def request(
    app,
    method,
    path,
    *,
    payload=None,
    raw_body: bytes | None = None,
    bearer: str | None = None,
    form=None,
    extra_headers: tuple[tuple[bytes, bytes], ...] = (),
):
    path, _, query = path.partition("?")
    body = json.dumps(payload).encode() if payload is not None else b""
    headers = [(b"content-type", b"application/json")] if body else []
    if raw_body is not None:
        body = raw_body
        headers = [(b"content-type", b"application/octet-stream")]
    if form is not None:
        body = multipart_body(form)
        headers.append((b"content-type", b"multipart/form-data; boundary=family-test"))
    if bearer is not None:
        headers.append((b"authorization", b"Bearer " + bearer.encode()))

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    messages = []

    async def send(message):
        messages.append(message)

    await app(
        {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "root_path": "",
            "query_string": query.encode(),
            "headers": headers + list(extra_headers),
            "server": ("localhost", 8000),
            "client": ("127.0.0.1", 1),
        },
        receive,
        send,
    )
    start = messages[0]
    content = b"".join(m.get("body", b"") for m in messages[1:])
    headers = dict(start["headers"])
    if headers.get(b"content-type", b"").startswith(b"application/json"):
        content = json.loads(content)
    return start["status"], headers, content if content else None


def multipart_body(parts: list[tuple[str, str | bytes]]) -> bytes:
    chunks = []
    for name, value in parts:
        chunks.append(b"--family-test\r\n")
        chunks.append(f'Content-Disposition: form-data; name="{name}"'.encode())
        if isinstance(value, bytes):
            chunks.append(b'; filename="fake.txt"\r\nContent-Type: text/plain')
        chunks.append(b"\r\n\r\n")
        chunks.extend([value.encode() if isinstance(value, str) else value, b"\r\n"])
    chunks.append(b"--family-test--\r\n")
    return b"".join(chunks)


def png(color: str = "red") -> bytes:
    data = BytesIO()
    with Image.new("RGB", (4, 4), color) as image:
        image.save(data, format="PNG")
    return data.getvalue()
