"""Small in-process sliding-window rate limiter.

Good enough for a single-user/family deployment. With several uvicorn workers
each worker keeps its own counters, so limits are per worker, not global.
"""

from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import HTTPException, Request

from .config import TRUST_PROXY

_hits: dict[str, deque[float]] = {}
_lock = threading.Lock()


def client_ip(request: Request) -> str:
    if TRUST_PROXY:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def check(key: str, limit: int, window_seconds: int) -> None:
    now = time.time()
    with _lock:
        bucket = _hits.setdefault(key, deque())
        while bucket and bucket[0] <= now - window_seconds:
            bucket.popleft()
        if len(bucket) >= limit:
            raise HTTPException(
                status_code=429,
                detail="Слишком много попыток. Подождите немного и попробуйте снова.",
            )
        bucket.append(now)
        if len(_hits) > 5000:
            cutoff = now - 3600
            for name, values in list(_hits.items()):
                if not values or values[-1] <= cutoff:
                    del _hits[name]


def reset() -> None:
    """Clear all counters (used by tests)."""
    with _lock:
        _hits.clear()
