from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


class RetryAfterTooLong(Exception):
    """La espera solicitada supera el límite permitido."""


def retry_after_seconds(value: str, maximum: float) -> float | None:
    value = value.strip()
    if not value:
        return None
    try:
        if value.isascii() and value.isdigit():
            digits = value.lstrip("0") or "0"
            if len(digits) > len(str(int(maximum))):
                raise RetryAfterTooLong
            seconds = float(int(digits))
        else:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)
            seconds = max(0.0, (date - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("Invalid Retry-After header.") from error
    if seconds > maximum:
        raise RetryAfterTooLong
    return seconds
