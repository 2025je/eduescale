from datetime import datetime, timedelta, timezone

from PySide6.QtCore import QThread

from eduescale.gui.services.database_reminder import (
    DatabaseReminder,
    database_freshness,
    reminder_due,
)


def test_reminder_uses_weekly_threshold_and_valid_timestamps():
    now = datetime(2026, 1, 8, tzinfo=timezone.utc)
    assert reminder_due("2026-01-01T00:00:00Z", now)
    assert not reminder_due((now - timedelta(days=6)).isoformat(), now)
    assert not reminder_due(None, now)
    assert not reminder_due("bad", now)
    assert not reminder_due("2026-01-01T00:00:00", now)
    assert database_freshness("2026-01-01T00:00:00Z", now) == "stale"
    assert database_freshness((now - timedelta(days=6)).isoformat(), now) == "recent"
    assert database_freshness(None, now) == "unknown"
    assert database_freshness("bad", now) == "unknown"
    assert database_freshness("2026-01-01T00:00:00", now) == "unknown"
    assert database_freshness((now + timedelta(days=1)).isoformat(), now) == "unknown"


def test_reminder_updates_when_metadata_changes(qtbot):
    reminder = DatabaseReminder()
    try:
        with qtbot.waitSignal(reminder.changed, timeout=1000):
            reminder.set_metadata({"updated_at": "2000-01-01T00:00:00Z"})
        assert reminder.due
        with qtbot.waitSignal(reminder.changed, timeout=1000):
            reminder.set_metadata(
                {"updated_at": datetime.now(timezone.utc).isoformat()}
            )
        assert not reminder.due
    finally:
        reminder.shutdown()


def test_scheduled_check_notifies_on_qt_thread(qtbot):
    reminder = DatabaseReminder()
    threads = []
    reminder.changed.connect(lambda: threads.append(QThread.currentThread()))
    try:
        reminder._updated_at = "2000-01-01T00:00:00Z"
        with qtbot.waitSignal(reminder.changed, timeout=5000):
            reminder._scheduler.reschedule_job(
                "offline-reminder", trigger="interval", seconds=0.1
            )
        assert reminder.due
        assert threads == [reminder.thread()]
    finally:
        reminder.shutdown()
