"""Celery tasks."""

from __future__ import annotations

from .celery_app import celery
from .pdf_jobs import process_pdf_job


@celery.task(name="app.process_pdf")
def process_pdf(job_id: str) -> None:
    process_pdf_job(job_id)
