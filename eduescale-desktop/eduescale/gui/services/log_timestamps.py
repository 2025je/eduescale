import logging
from datetime import datetime

LOGGER = logging.getLogger(__name__)


def local_log_timestamp(value: str) -> str:
    try:
        timestamp = datetime.fromisoformat(
            value[:-1] + "+00:00" if value.endswith("Z") else value
        )
    except ValueError:
        return value
    if timestamp.utcoffset() is None:
        return value
    try:
        return timestamp.astimezone().isoformat(sep=" ")
    except (OSError, OverflowError, ValueError):
        LOGGER.warning("Could not convert a log timestamp to local time.")
        return value
