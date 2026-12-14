from __future__ import annotations

import asyncio

from app.core.middleware import BodySizeLimitMiddleware


async def _ok_app(scope, receive, send):
    while True:
        message = await receive()
        if not message.get("more_body"):
            break
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


def _run(middleware, headers, chunks):
    queue = list(chunks)
    sent: list[dict] = []

    async def receive():
        if queue:
            return queue.pop(0)
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "headers": headers}
    asyncio.run(middleware(scope, receive, send))
    return sent


def test_body_limit_rejects_large_content_length() -> None:
    sent = _run(
        BodySizeLimitMiddleware(_ok_app, max_bytes=10),
        [(b"content-length", b"100")],
        [],
    )
    assert sent[0]["status"] == 413


def test_body_limit_rejects_chunked_overflow() -> None:
    sent = _run(
        BodySizeLimitMiddleware(_ok_app, max_bytes=10),
        [],
        [
            {"type": "http.request", "body": b"123456", "more_body": True},
            {"type": "http.request", "body": b"78901", "more_body": False},
        ],
    )
    assert sent[0]["status"] == 413


def test_body_limit_ignores_empty_content_length() -> None:
    sent = _run(
        BodySizeLimitMiddleware(_ok_app, max_bytes=10),
        [(b"content-length", b"")],
        [],
    )
    assert sent[0]["status"] == 200


def test_body_limit_allows_small_chunked_body() -> None:
    sent = _run(
        BodySizeLimitMiddleware(_ok_app, max_bytes=10),
        [],
        [
            {"type": "http.request", "body": b"12345", "more_body": True},
            {"type": "http.request", "body": b"6789", "more_body": False},
        ],
    )
    assert sent[0]["status"] == 200
