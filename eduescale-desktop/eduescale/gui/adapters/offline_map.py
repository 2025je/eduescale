import logging
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

from eduescale.application.errors import DataAccessError, SearchCancelled
from eduescale.application.use_cases.offline_database import OfflineDatabaseUseCases
from eduescale.gui.models.school_map import SchoolMapAccumulator

LOGGER = logging.getLogger(__name__)


class _MapSignals(QObject):
    schoolsReceived = Signal(int, list)
    detailsReceived = Signal(int, list)
    failed = Signal(int, str)
    finished = Signal(int)


class _MapJob(QRunnable):
    def __init__(
        self, request_id: int, database_path: Path, use_cases: OfflineDatabaseUseCases
    ):
        super().__init__()
        self.request_id = request_id
        self.database_path = database_path
        self.use_cases = use_cases
        self.cancelled = threading.Event()
        self.signals = _MapSignals()
        self.accumulator = SchoolMapAccumulator()
        self.sent_ids: set[str] = set()

    def run(self):
        try:
            if not self.cancelled.is_set():
                self.use_cases.stream_schools(
                    self.database_path, self.cancelled.is_set, self._receive_batch
                )
        except SearchCancelled:
            pass
        except (DataAccessError, OSError, TypeError, ValueError) as error:
            LOGGER.exception(
                "Could not load offline schools from %s.", self.database_path
            )
            self.signals.failed.emit(self.request_id, str(error))
        finally:
            self.signals.finished.emit(self.request_id)

    def _receive_batch(self, records: list[dict[str, object]]) -> None:
        points = []
        details_batch = self.accumulator.add_batch(records)
        if details_batch and not self.cancelled.is_set():
            self.signals.detailsReceived.emit(self.request_id, details_batch)
        for details in details_batch:
            school_id = str(details["schoolId"])
            if school_id not in self.sent_ids:
                self.sent_ids.add(school_id)
                points.append(
                    {
                        "schoolId": school_id,
                        "nombre": details["nombre"],
                        "longitud": details["longitud"],
                        "latitud": details["latitud"],
                    }
                )
        if points and not self.cancelled.is_set():
            self.signals.schoolsReceived.emit(self.request_id, points)


class OfflineMapRunner(QObject):
    schoolsReceived = Signal(list)
    detailsReceived = Signal(list)
    failed = Signal(str)
    finished = Signal()

    def __init__(
        self, use_cases: OfflineDatabaseUseCases, parent: QObject | None = None
    ):
        super().__init__(parent)
        self._use_cases = use_cases
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)
        self._request_id = 0
        self._jobs: dict[int, _MapJob] = {}

    def start(self, database_path: Path) -> None:
        self.cancel()
        job = _MapJob(self._request_id, database_path, self._use_cases)
        job.signals.schoolsReceived.connect(self._receive_schools)
        job.signals.detailsReceived.connect(self._receive_details)
        job.signals.failed.connect(self._failed)
        job.signals.finished.connect(self._finished)
        self._jobs[job.request_id] = job
        self._thread_pool.start(job)

    def cancel(self) -> None:
        self._request_id += 1
        for job in self._jobs.values():
            job.cancelled.set()

    def shutdown(self) -> None:
        self.cancel()
        self._thread_pool.waitForDone()
        self._jobs.clear()

    @Slot(int, list)
    def _receive_schools(self, request_id: int, points: list) -> None:
        if request_id == self._request_id:
            self.schoolsReceived.emit(points)

    @Slot(int, list)
    def _receive_details(self, request_id: int, details: list) -> None:
        if request_id == self._request_id:
            self.detailsReceived.emit(details)

    @Slot(int, str)
    def _failed(self, request_id: int, details: str) -> None:
        if request_id == self._request_id:
            self.failed.emit(details)

    @Slot(int)
    def _finished(self, request_id: int) -> None:
        self._jobs.pop(request_id, None)
        if request_id == self._request_id:
            self.finished.emit()
