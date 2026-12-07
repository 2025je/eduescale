import json
import logging

from PySide6.QtCore import (
    qCritical,
    qInstallMessageHandler,
    qSetMessagePattern,
    qWarning,
)

from eduescale.gui.adapters.qt_logging import (
    QT_MESSAGE_PATTERN,
    log_qt_message,
)
from eduescale.infrastructure.runtime.logging_config import configure_logging


def test_qt_messages_are_forwarded_to_python_logging(caplog, tmp_path):
    logger = logging.getLogger("eduescale")
    previous_handlers = tuple(logger.handlers)
    previous_level = logger.level
    log_path = configure_logging(tmp_path)
    qSetMessagePattern(QT_MESSAGE_PATTERN)
    previous_handler = qInstallMessageHandler(log_qt_message)
    try:
        with caplog.at_level(logging.WARNING, logger="eduescale.qt"):
            qWarning("QML warning")
            qCritical("Qt critical error")
    finally:
        qInstallMessageHandler(previous_handler)
        for handler in tuple(logger.handlers):
            if handler not in previous_handlers:
                logger.removeHandler(handler)
                handler.close()
        logger.setLevel(previous_level)

    assert [record.levelno for record in caplog.records] == [
        logging.WARNING,
        logging.ERROR,
    ]
    assert caplog.records[0].message.endswith("QML warning")
    assert caplog.records[1].message.endswith("Qt critical error")
    assert all(record.qt_category for record in caplog.records)
    assert all(record.qt_line >= 0 for record in caplog.records)
    assert all("qt_file" in record.__dict__ for record in caplog.records)
    assert all("qt_function" in record.__dict__ for record in caplog.records)
    entries = [
        json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()
    ]
    assert [entry["level"] for entry in entries] == ["warning", "error"]
    assert entries[0]["event"].endswith("QML warning")
    assert entries[1]["event"].endswith("Qt critical error")
    assert all(
        {"qt_category", "qt_file", "qt_line", "qt_function"} <= entry.keys()
        for entry in entries
    )
