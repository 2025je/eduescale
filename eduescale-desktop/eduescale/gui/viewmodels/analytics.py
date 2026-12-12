import logging
import sqlite3
import threading
import time
from pathlib import Path

import duckdb
import psutil
from PySide6.QtCore import Property, QObject, QRunnable, QThreadPool, Signal, Slot

from eduescale.gui.services.dataset_analytics import (
    AnalysisCancelled,
    AnalyticsSummary,
    analyze_dataset,
)
from eduescale.gui.services.resource_diagnostics import (
    format_bytes,
    read_resource_diagnostics,
)

LOGGER = logging.getLogger(__name__)


class _Signals(QObject):
    completed = Signal(int, object, str)
    progress = Signal(int, float, str, bool)


class _AnalysisTask(QRunnable):
    def __init__(
        self, path: Path, token: int, cancelled: threading.Event, signals: _Signals
    ):
        super().__init__()
        self.path = path
        self.token = token
        self.cancelled = cancelled
        self.signals = signals
        self._last_percent = -1
        self._last_update = 0.0

    def _report_progress(self, processed: int, total: int, aggregating: bool) -> None:
        fraction = processed / total if total else 0.0
        if aggregating:
            message = (
                f"Leídos {processed:,} de {total:,} registros. Calculando totales…"
            )
        else:
            message = (
                f"Leyendo registros: {processed:,} de {total:,} "
                f"({fraction * 100:.1f} %)"
            )
            now = time.monotonic()
            percent = int(fraction * 100)
            if percent == self._last_percent and now - self._last_update < 0.2:
                return
            self._last_percent = percent
            self._last_update = now
        self.signals.progress.emit(self.token, fraction, message, aggregating)

    def run(self) -> None:
        try:
            result = analyze_dataset(self.path, self.cancelled, self._report_progress)
        except AnalysisCancelled:
            self.signals.completed.emit(self.token, None, "")
        except (OSError, sqlite3.Error, duckdb.Error, ValueError, TypeError) as error:
            LOGGER.exception("Could not analyze dataset %s.", self.path)
            self.signals.completed.emit(self.token, None, str(error))
        else:
            self.signals.completed.emit(self.token, result, "")


def _format_summary(summary: AnalyticsSummary) -> str:
    lines = [f"Total de registros/ofertas: {summary.total}"]
    for title, entries in (
        ("Departamentos", summary.departments),
        ("Gestión", summary.management),
        ("Nivel", summary.levels),
    ):
        lines.extend(("", title))
        lines.extend(f"  {label}: {count}" for label, count in entries)
    return "\n".join(lines)


class AnalyticsViewModel(QObject):
    changed = Signal()

    def __init__(self, data_directory: Path, parent: QObject | None = None):
        super().__init__(parent)
        self._data_directory = data_directory
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._signals = _Signals(self)
        self._signals.completed.connect(self._completed)
        self._signals.progress.connect(self._progress)
        self._cancelled = threading.Event()
        self._token = 0
        self._running = False
        self._content = ""
        self._error = ""
        self._progress_value = 0.0
        self._progress_message = ""
        self._progress_indeterminate = True
        self._resources = ""
        self._resource_error = ""
        self._resource_process: psutil.Process | None = None

    @Property(bool, notify=changed)
    def running(self) -> bool:
        return self._running

    @Property(str, notify=changed)
    def content(self) -> str:
        return self._content

    @Property(str, notify=changed)
    def error(self) -> str:
        return self._error

    @Property(float, notify=changed)
    def progress(self) -> float:
        return self._progress_value

    @Property(str, notify=changed)
    def progressMessage(self) -> str:
        return self._progress_message

    @Property(bool, notify=changed)
    def progressIndeterminate(self) -> bool:
        return self._progress_indeterminate

    @Property(str, notify=changed)
    def resources(self) -> str:
        return self._resources

    @Property(str, notify=changed)
    def resourceError(self) -> str:
        return self._resource_error

    @Slot()
    def refreshResources(self) -> None:
        try:
            if self._resource_process is None:
                self._resource_process = psutil.Process()
                self._resource_process.cpu_percent(interval=None)
                cpu = "calculando…"
            else:
                cpu = f"{self._resource_process.cpu_percent(interval=None):.1f} %"
            resources = read_resource_diagnostics(
                self._data_directory, self._resource_process
            )
        except (OSError, psutil.Error) as error:
            message = str(error) or type(error).__name__
            if message != self._resource_error:
                LOGGER.exception("Could not read resource diagnostics.")
            self._resource_process = None
            self._resources = ""
            self._resource_error = message
        else:
            self._resource_error = ""
            self._resources = (
                f"CPU del proceso: {cpu} (100 % = un núcleo)\n"
                f"Memoria del proceso: "
                f"{resources.process_memory_bytes / (1024**2):.1f} MiB\n"
                f"Memoria del sistema utilizada: "
                f"{format_bytes(resources.system_memory_used_bytes)} / "
                f"{format_bytes(resources.system_memory_total_bytes)}\n"
                f"Espacio libre en el disco de datos: "
                f"{format_bytes(resources.disk_free_bytes)} / "
                f"{format_bytes(resources.disk_total_bytes)}"
            )
        self.changed.emit()

    @Slot()
    def stopResourceMonitoring(self) -> None:
        self._resource_process = None

    def start(self, path: Path | None, error: str = "") -> None:
        if self._running:
            return
        self._content = ""
        self._error = error
        if path is None:
            self.changed.emit()
            return
        self._token += 1
        self._cancelled = threading.Event()
        self._running = True
        self._progress_value = 0.0
        self._progress_message = "Contando registros…"
        self._progress_indeterminate = True
        self.changed.emit()
        self._pool.start(
            _AnalysisTask(path, self._token, self._cancelled, self._signals)
        )

    @Slot()
    def cancel(self) -> None:
        self._cancelled.set()
        self._token += 1
        self._running = False
        self._content = ""
        self._error = ""
        self._progress_message = ""
        self.changed.emit()

    @Slot(int, float, str, bool)
    def _progress(
        self, token: int, value: float, message: str, indeterminate: bool
    ) -> None:
        if token != self._token or not self._running:
            return
        self._progress_value = value
        self._progress_message = message
        self._progress_indeterminate = indeterminate
        self.changed.emit()

    @Slot(int, object, str)
    def _completed(self, token: int, summary: object, error: str) -> None:
        if token != self._token:
            return
        self._running = False
        self._error = error
        if isinstance(summary, AnalyticsSummary):
            self._content = _format_summary(summary)
        self.changed.emit()

    def shutdown(self) -> None:
        self._cancelled.set()
        self._token += 1
        self._pool.clear()
        self._pool.waitForDone()
