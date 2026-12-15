import logging
from datetime import datetime, timedelta, timezone
from functools import partial

from apscheduler.schedulers.background import BackgroundScheduler  # type: ignore[import-untyped]
from PySide6.QtCore import QObject, Signal, Slot

LOGGER = logging.getLogger(__name__)
REMINDER_INTERVAL = timedelta(days=7)


def _stop_scheduler(scheduler: BackgroundScheduler, *_args: object) -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)


def database_freshness(updated_at: str | None, now: datetime) -> str:
    if not updated_at:
        return "unknown"
    try:
        updated = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
    except ValueError:
        LOGGER.warning("Invalid offline database update date: %r", updated_at)
        return "unknown"
    if updated.tzinfo is None:
        LOGGER.warning("Offline database update date has no timezone: %r", updated_at)
        return "unknown"
    if updated > now:
        LOGGER.warning("Offline database update date is in the future: %r", updated_at)
        return "unknown"
    return "stale" if now - updated >= REMINDER_INTERVAL else "recent"


def reminder_due(updated_at: str | None, now: datetime) -> bool:
    return database_freshness(updated_at, now) == "stale"


class DatabaseReminder(QObject):
    changed = Signal()
    _checkRequested = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._updated_at: str | None = None
        self.due = False
        self._checkRequested.connect(self.check)
        self._scheduler = BackgroundScheduler(daemon=True, timezone=timezone.utc)
        self._scheduler.add_job(
            self._checkRequested.emit, "interval", hours=1, id="offline-reminder"
        )
        self._scheduler.start()
        self.destroyed.connect(partial(_stop_scheduler, self._scheduler))

    def set_metadata(self, metadata: dict[str, str] | None) -> None:
        self._updated_at = metadata.get("updated_at") if metadata else None
        self.check()

    @property
    def updated_at(self) -> str | None:
        return self._updated_at

    @Slot()
    def check(self) -> None:
        due = reminder_due(self._updated_at, datetime.now(timezone.utc))
        if self.due != due:
            self.due = due
            self.changed.emit()

    def shutdown(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=True)
