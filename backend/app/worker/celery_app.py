"""Celery application: Redis broker/result backend."""

from __future__ import annotations

from celery import Celery

from ..core.config import CELERY_TASK_ALWAYS_EAGER, REDIS_URL

celery = Celery(
    "watchyourbody",
    broker=REDIS_URL,
    backend=REDIS_URL,
)

celery.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_always_eager=CELERY_TASK_ALWAYS_EAGER,
    task_eager_propagates=False,
    broker_connection_retry_on_startup=True,
)

# Register tasks in the worker. The import is intentionally at the end: tasks
# import `celery` from this module, which is already defined by now.
from . import tasks  # noqa: E402,F401
