from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


def retry_after_seconds(value: str, maximum: float) -> float | None:
    value = value.strip()
    if not value:
        return None
    try:
        if value.isascii() and value.isdigit():
            return float(min(int(value), maximum))
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return min(
            max(0.0, (date - datetime.now(timezone.utc)).total_seconds()), maximum
        )
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("Invalid Retry-After header.") from error
