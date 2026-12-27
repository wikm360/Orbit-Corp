"""What other features may call. Each hook is a no-op when the lab is off and never raises."""

import logging
import uuid

from app.core.config import get_settings
from app.features.data_lab import queue

logger = logging.getLogger(__name__)


def report_files_attached(report_id: uuid.UUID, user_id: uuid.UUID | None = None) -> None:
    """A volume report got files: let the lab copy and read them too, in its own worker."""
    if not get_settings().data_lab_enabled:
        return
    try:
        queue.enqueue_report_import(report_id, user_id)
    except Exception:  # the volume report must work even if the lab cannot be reached
        logger.warning("Could not queue the data-lab import of report %s", report_id, exc_info=True)
