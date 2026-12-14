"""Celery tasks."""

from __future__ import annotations

from ..services.pdf_jobs import process_pdf_job
from .celery_app import celery


@celery.task(name="app.process_pdf")
def process_pdf(job_id: str) -> None:
    process_pdf_job(job_id)
