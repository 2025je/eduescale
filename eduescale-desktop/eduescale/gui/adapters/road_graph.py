import logging
import sys
import threading
from pathlib import Path

from PySide6.QtCore import Property, QObject, QRunnable, QThreadPool, Signal, Slot

from eduescale.application.errors import SearchCancelled
from eduescale.gui.services.task_timings import TaskTimer
from eduescale.infrastructure.routing.roads import download_graph

LOGGER = logging.getLogger(__name__)


class _DownloadSignals(QObject):
    progress = Signal(float, float)
    status = Signal(str)
    completed = Signal()
    failed = Signal(str)
    finished = Signal()


class DownloadJob(QRunnable):
    def __init__(self, path: Path):
        super().__init__()
        self.path = path
        self.cancelled = threading.Event()
        self.signals = _DownloadSignals()
        self._last_progress = 0
        self._last_total = 0

    def run(self):
        timer = TaskTimer("Descargar red vial")
        try:
            download_graph(
                self.path,
                self.cancelled.is_set,
                self._progress,
                self.signals.status.emit,
            )
        except SearchCancelled:
            timer.finish("Cancelada")
        except Exception as error:
            timer.finish("Fallida")
            LOGGER.exception("Could not download the offline road graph.")
            self.signals.failed.emit(str(error))
        else:
            timer.finish("Completada")
            self.signals.completed.emit()
        finally:
            self.signals.finished.emit()

    def _progress(self, received: int, total: int) -> None:
        if (
            received < self._last_progress
            or total != self._last_total
            or received - self._last_progress >= 1024 * 1024
            or received == total
        ):
            self._last_progress = received
            self._last_total = total
            self.signals.progress.emit(received, total)


class RoadGraphManager(QObject):
    stateChanged = Signal()

    def __init__(
        self,
        data_directory: Path,
        parent: QObject | None = None,
        *,
        offline: bool = False,
    ):
        super().__init__(parent)
        self._offline = offline
        self.path = data_directory / "routing" / "peru.tar"
        self._pool = QThreadPool(self)
        self._job: DownloadJob | None = None
        self._busy = False
        self._progress = 0.0
        self._total = 0.0
        self._error = ""
        self._status = ""

    @Property(bool, constant=True)
    def supported(self) -> bool:
        return sys.version_info >= (3, 12)

    @Property(bool, notify=stateChanged)
    def available(self) -> bool:
        return self.path.is_file()

    @Property(bool, notify=stateChanged)
    def busy(self) -> bool:
        return self._busy

    @Property(float, notify=stateChanged)
    def progress(self) -> float:
        return self._progress / self._total if self._total else 0

    @Property(bool, notify=stateChanged)
    def progressKnown(self) -> bool:
        return self._total > 0

    @Property(str, notify=stateChanged)
    def progressText(self) -> str:
        received = self._progress / (1024 * 1024)
        if self._total:
            total = self._total / (1024 * 1024)
            text = f"{received:.1f} de {total:.1f} MiB ({self.progress:.0%})"
        else:
            text = f"{received:.1f} MiB descargados"
        return f"{text} · {self._status}" if self._status else text

    @Property(str, notify=stateChanged)
    def error(self) -> str:
        return self._error

    @Slot()
    def download(self) -> None:
        if self._busy:
            return
        if self._offline:
            self._error = "La descarga no está disponible en modo offline."
            self.stateChanged.emit()
            return
        if not self.supported:
            self._error = "Las rutas por carretera requieren Python 3.12 o superior."
            self.stateChanged.emit()
            return
        job = DownloadJob(self.path)
        job.signals.progress.connect(self._set_progress)
        job.signals.status.connect(self._set_status)
        job.signals.completed.connect(self._completed)
        job.signals.failed.connect(self._failed)
        job.signals.finished.connect(self._finished)
        self._job = job
        self._busy = True
        self._progress = 0
        self._total = 0
        self._error = ""
        self._status = ""
        self.stateChanged.emit()
        self._pool.start(job)

    @Slot(float, float)
    def _set_progress(self, received: float, total: float) -> None:
        self._progress = received
        self._total = total
        self.stateChanged.emit()

    @Slot(str)
    def _set_status(self, status: str) -> None:
        self._status = status
        self.stateChanged.emit()

    @Slot()
    def _completed(self) -> None:
        self.stateChanged.emit()

    @Slot(str)
    def _failed(self, error: str) -> None:
        self._error = error
        self.stateChanged.emit()

    @Slot()
    def _finished(self) -> None:
        self._job = None
        self._busy = False
        self.stateChanged.emit()

    def shutdown(self) -> None:
        if self._job is not None:
            self._job.cancelled.set()
        self._pool.waitForDone()
        self._job = None
