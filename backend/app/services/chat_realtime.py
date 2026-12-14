"""WebSocket fan-out for chat events, with Redis pub/sub across workers."""

from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

import redis.asyncio as aioredis
from fastapi import WebSocket

from ..core.config import REDIS_URL

logger = logging.getLogger(__name__)

CHANNEL = "wyb:chat-events"


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[user_id].add(websocket)

    async def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.get(user_id, set()).discard(websocket)
            if not self._connections.get(user_id):
                self._connections.pop(user_id, None)

    async def send(self, user_id: int, payload: dict[str, Any]) -> None:
        for websocket in list(self._connections.get(user_id, set())):
            try:
                await websocket.send_json(payload)
            except Exception:
                await self.disconnect(user_id, websocket)


manager = ConnectionManager()

_redis: aioredis.Redis | None = None
_listener_task: asyncio.Task | None = None


async def _dispatch(user_ids: Iterable[int], payload: dict[str, Any]) -> None:
    for user_id in set(user_ids):
        await manager.send(user_id, payload)


async def publish_chat_event(user_ids: Iterable[int], payload: dict[str, Any]) -> None:
    ids = sorted(set(user_ids))
    if _redis is not None:
        try:
            await _redis.publish(
                CHANNEL,
                json.dumps({"user_ids": ids, "payload": payload}, ensure_ascii=False),
            )
            return
        except Exception as exc:  # noqa: BLE001 - fall back to local delivery
            logger.warning("Redis chat publish failed: %s", exc)
    await _dispatch(ids, payload)


async def _listen() -> None:
    global _redis
    client = aioredis.from_url(REDIS_URL, decode_responses=True)
    try:
        await client.ping()
    except Exception as exc:  # noqa: BLE001 - realtime is optional
        logger.warning("Chat realtime disabled: Redis unavailable (%s)", exc)
        await client.aclose()
        return

    _redis = client
    pubsub = client.pubsub()
    await pubsub.subscribe(CHANNEL)
    try:
        async for message in pubsub.listen():
            if message.get("type") != "message":
                continue
            try:
                data = json.loads(message["data"])
            except (TypeError, ValueError):
                continue
            await _dispatch(data.get("user_ids", []), data.get("payload", {}))
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001 - keep the web app alive
        logger.warning("Chat realtime listener stopped: %s", exc)
    finally:
        _redis = None
        await pubsub.aclose()
        await client.aclose()


def start_realtime() -> None:
    global _listener_task
    if _listener_task is None or _listener_task.done():
        _listener_task = asyncio.create_task(_listen())


async def stop_realtime() -> None:
    global _listener_task
    task = _listener_task
    _listener_task = None
    if task is not None:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
