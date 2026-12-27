"""The lab's own RQ queue, so parsing big workbooks never delays ingestion or volume reports.

`hooks.report_files_attached` is the only thing other features call; it must never make their request fail.
"""

import logging
import uuid

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def _queue():
    from redis import Redis
    from rq import Queue

    settings = get_settings()
    return Queue(settings.data_lab_queue_name, connection=Redis.from_url(settings.redis_url))  # lazy: never at import


def enqueue_file(file_id: uuid.UUID) -> None:
    _queue().enqueue("app.features.data_lab.pipeline.process_file_sync", file_id,
                     job_timeout=get_settings().data_lab_job_timeout_seconds)


def enqueue_report_import(report_id: uuid.UUID, user_id: uuid.UUID | None) -> None:
    _queue().enqueue("app.features.data_lab.pipeline.import_report_sync", report_id, user_id,
                     job_timeout=get_settings().data_lab_job_timeout_seconds)
