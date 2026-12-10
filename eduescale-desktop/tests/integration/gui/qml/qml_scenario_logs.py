import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import (
    Q_ARG,
    QMetaObject,
    QPointF,
    Qt,
)
from shiboken6 import delete

from .qml_smoke_common import (
    child,
    qml_warnings,
    view_model,
    wait_for_frame,
    window,
)


def run(qtbot):
    log_directory = Path(sys.argv[2]).parent / "logs"
    log_directory.mkdir()
    active_log = log_directory / "eduescale.log"
    backup_log = log_directory / "eduescale.log.1"
    active_log.write_text("primer mensaje\n", encoding="utf-8")
    backup_log.write_text("mensaje anterior\n", encoding="utf-8")
    timings_button = child("openTaskTimingsButton")
    timings_dialog = child("taskTimingsDialog")
    timings_content = child("taskTimingsContent")
    window.resize(560, 600)
    wait_for_frame(qtbot)
    header = child("dashboardHeader")
    assert (
        timings_button.mapToItem(header, QPointF(timings_button.width(), 0)).x()
        <= header.width()
    )
    theme = child("themeModeSelector")
    assert theme.mapToItem(header, QPointF(theme.width(), 0)).x() <= header.width()
    assert child("brandTitle").width() > 0
    timings_button.click()
    qtbot.waitUntil(lambda: timings_dialog.property("visible"))
    assert timings_content.property("text") == ""
    timing = json.dumps(
        {
            "logger": "eduescale.task_timings",
            "timestamp": "2026-11-19T15:00:00Z",
            "task_name": "Búsqueda",
            "task_outcome": "Completada",
            "task_duration_seconds": 1.234,
        }
    )
    active_log.write_text(timing + "\n", encoding="utf-8")
    qtbot.waitUntil(lambda: "1.234 s" in timings_content.property("text"), timeout=5000)
    local_timestamp = datetime(2026, 11, 19, 15, tzinfo=timezone.utc).astimezone()
    assert local_timestamp.isoformat(sep=" ") in timings_content.property("text")
    child("closeTaskTimingsButton").click()
    qtbot.waitUntil(lambda: not timings_dialog.property("visible"))
    timings_button.click()
    qtbot.waitUntil(lambda: "Búsqueda" in timings_content.property("text"))
    child("closeTaskTimingsButton").click()
    qtbot.waitUntil(lambda: not timings_dialog.property("visible"))
    active_log.write_text("primer mensaje\n", encoding="utf-8")
    logs_button = child("openLogsButton")
    logs_dialog = child("logViewerDialog")
    log_selector = child("logFileSelector")
    level_selector = child("logLevelSelector")
    log_content = child("logViewerContent")
    assert not logs_dialog.property("visible")
    logs_button.click()
    qtbot.waitUntil(
        lambda: log_content.property("text") == "primer mensaje\n", timeout=5000
    )
    assert logs_dialog.property("visible")
    assert log_content.property("readOnly")
    assert log_content.property("selectByMouse")
    assert log_content.property("text") == "primer mensaje\n"
    assert level_selector.property("currentText") == "Todos los niveles"
    active_log.write_text("mensaje actualizado\n", encoding="utf-8")
    qtbot.waitUntil(
        lambda: log_content.property("text") == "mensaje actualizado\n", timeout=5000
    )
    assert log_content.property("text") == "mensaje actualizado\n"
    active_log.write_text("línea de registro\n" * 280000 + "último\n", encoding="utf-8")
    qtbot.waitUntil(
        lambda: log_content.property("text").endswith("último\n"), timeout=5000
    )
    assert log_content.property("text").endswith("último\n")
    assert len(log_content.property("text").encode("utf-8")) <= 16387
    previous_page_button = child("previousLogPageButton")
    next_page_button = child("nextLogPageButton")
    first_page_button = child("firstLogPageButton")
    last_page_button = child("lastLogPageButton")
    page_selector = child("logPageSelector")
    assert previous_page_button.property("enabled")
    assert not next_page_button.property("enabled")
    initial_window_size = (window.width(), window.height())
    window.resize(560, 600)
    wait_for_frame(qtbot)
    dialog_content = logs_dialog.property("contentItem")
    assert (
        last_page_button.mapToItem(
            dialog_content, QPointF(last_page_button.width(), 0)
        ).x()
        <= dialog_content.width() + 1
    )
    first_page_button.click()
    qtbot.waitUntil(lambda: page_selector.property("value") == 1)
    assert not first_page_button.property("enabled")
    page_editor = page_selector.property("contentItem")
    page_editor.forceActiveFocus()
    qtbot.keyClick(window, Qt.Key_A, Qt.ControlModifier)
    qtbot.keyClick(window, Qt.Key_7)
    qtbot.keyClick(window, Qt.Key_Return)
    qtbot.waitUntil(lambda: page_selector.property("value") == 7)
    assert view_model.logViewer.pageNumber == 7
    last_page_button.click()
    qtbot.waitUntil(
        lambda: page_selector.property("value") == view_model.logViewer.pageCount
    )
    window.resize(*initial_window_size)
    wait_for_frame(qtbot)
    previous_page_button.click()
    qtbot.waitUntil(lambda: next_page_button.property("enabled"))
    qtbot.waitUntil(lambda: not log_content.property("text").endswith("último\n"))
    next_page_button.click()
    qtbot.waitUntil(lambda: log_content.property("text").endswith("último\n"))
    log_selector.setProperty("currentIndex", 1)
    assert QMetaObject.invokeMethod(log_selector, "activated", Q_ARG(int, 1))
    qtbot.waitUntil(lambda: log_content.property("text") == "mensaje anterior\n")
    structured_log = (
        json.dumps(
            {
                "timestamp": "2026-11-19T15:00:00Z",
                "level": "warning",
                "logger": "eduescale.gui",
                "event": "Mensaje estructurado",
                "😀operation": "search",
            },
            ensure_ascii=False,
        )
        + "\n"
    )
    backup_log.write_text(structured_log, encoding="utf-8")
    view_model.logViewer.refresh()
    qtbot.waitUntil(lambda: "WARNING" in log_content.property("text"))
    assert local_timestamp.isoformat(sep=" ") in log_content.property("text")
    assert "Mensaje estructurado" in log_content.property("text")
    assert "😀operation: search" in log_content.property("text")
    assert structured_log not in log_content.property("text")
    quick_log_document = log_content.property("textDocument")
    log_document = quick_log_document.textDocument()

    def color_for_text(block, value):
        assert value in block.text()
        offset = len(block.text().split(value, 1)[0].encode("utf-16-le")) // 2
        for item in block.layout().formats():
            if item.start <= offset < item.start + item.length:
                return item.format.foreground().color().name()
        return None

    header = log_document.firstBlock()
    assert color_for_text(header, "2026") is not None
    assert color_for_text(header, "WARNING") is not None
    assert color_for_text(header, "eduescale.gui") is not None
    detail = log_document.findBlockByNumber(2)
    assert color_for_text(detail, "😀") == color_for_text(detail, "operation")
    assert color_for_text(detail, "operation") is not None
    assert color_for_text(detail, "search") is None
    child("rawLogToggle").click()
    qtbot.waitUntil(lambda: log_content.property("text") == structured_log)
    assert not log_document.firstBlock().layout().formats()
    child("rawLogToggle").click()
    qtbot.waitUntil(lambda: "WARNING" in log_content.property("text"))
    qtbot.waitUntil(
        lambda: color_for_text(log_document.firstBlock(), "WARNING") is not None
    )
    records = [
        json.dumps(
            {
                "timestamp": "2026-11-19T15:00:00Z",
                "level": level,
                "logger": "eduescale.gui",
                "event": "Mensaje <seguro> 😀",
            },
            ensure_ascii=False,
        )
        for level in ("debug", "info", "warning", "error", "critical")
    ]
    backup_log.write_text("\n".join(records) + "\n", encoding="utf-8")
    view_model.setThemeMode("light")
    view_model.logViewer.refresh()
    wait_for_frame(qtbot)
    light_colors = [
        color_for_text(log_document.findBlockByNumber(index * 3), level.upper())
        for index, level in enumerate(("debug", "info", "warning", "error", "critical"))
    ]
    assert None not in light_colors and len(set(light_colors)) == 5
    first_header = log_document.firstBlock()
    assert color_for_text(first_header, "2026") is not None
    assert color_for_text(first_header, "eduescale.gui") is not None
    assert color_for_text(first_header, "2026") != color_for_text(
        first_header, "eduescale.gui"
    )
    assert "Mensaje <seguro> 😀" in log_content.property("text")
    view_model.setThemeMode("dark")
    wait_for_frame(qtbot)
    dark_colors = [
        color_for_text(log_document.findBlockByNumber(index * 3), level.upper())
        for index, level in enumerate(("debug", "info", "warning", "error", "critical"))
    ]
    assert None not in dark_colors and len(set(dark_colors)) == 5
    assert all(light != dark for light, dark in zip(light_colors, dark_colors))
    level_selector.setProperty("currentIndex", 4)
    assert QMetaObject.invokeMethod(level_selector, "activated", Q_ARG(int, 4))
    qtbot.waitUntil(
        lambda: (
            "ERROR" in log_content.property("text")
            and all(
                level not in log_content.property("text")
                for level in ("DEBUG", "INFO", "WARNING", "CRITICAL")
            )
        )
    )
    level_selector.setProperty("currentIndex", 0)
    assert QMetaObject.invokeMethod(level_selector, "activated", Q_ARG(int, 0))
    qtbot.waitUntil(
        lambda: all(
            level in log_content.property("text")
            for level in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
        )
    )
    view_model.setThemeMode("system")
    qtbot.waitUntil(lambda: view_model.themeMode == "system")
    child("clearAllLogsButton").click()
    qtbot.waitUntil(lambda: log_content.property("text") == "")
    assert log_selector.property("currentIndex") == 0
    assert active_log.read_text(encoding="utf-8") == ""
    assert not backup_log.exists()
    assert child("logViewerError").property("text") == ""
    child("closeLogsButton").click()
    qtbot.waitUntil(lambda: not logs_dialog.property("visible"))
    view_model.shutdown()
    logs_button.click()
    qtbot.waitUntil(lambda: logs_dialog.property("visible"))
    qml_warnings.clear()
    delete(view_model.logViewer)
    qtbot.waitUntil(lambda: child("logViewerError").property("visible"))
    assert not qml_warnings, "\n".join(warning.toString() for warning in qml_warnings)
    assert "no está disponible" in child("logViewerError").property("text")
    assert not child("logRefreshTimer").property("running")
    assert not log_selector.property("enabled")
    assert not page_selector.property("enabled")
    assert not first_page_button.property("enabled")
    assert not last_page_button.property("enabled")
    assert QMetaObject.invokeMethod(log_selector, "activated", Q_ARG(int, 0))
    assert QMetaObject.invokeMethod(page_selector, "valueModified")
    child("closeLogsButton").click()
    qtbot.waitUntil(lambda: not logs_dialog.property("visible"))
    logs_button.click()
    qtbot.waitUntil(lambda: logs_dialog.property("visible"))
    assert child("logViewerError").property("visible")
    assert not qml_warnings, "\n".join(warning.toString() for warning in qml_warnings)
    child("closeLogsButton").click()
    qtbot.waitUntil(lambda: not logs_dialog.property("visible"))
