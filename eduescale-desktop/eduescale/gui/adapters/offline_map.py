import logging
import sqlite3
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

from eduescale.application.errors import DataAccessError, SearchCancelled
from eduescale.application.use_cases.offline_database import OfflineDatabaseUseCases
from eduescale.gui.contracts.ports import DEFAULT_VISIBLE_SCHOOL_LIMIT
from eduescale.gui.services.task_timings import TaskTimer
from eduescale.infrastructure.persistence.school_spatial_index import SchoolSpatialIndex

LOGGER = logging.getLogger(__name__)


class _MapSignals(QObject):
    indexed = Signal(int)
    viewport = Signal(int, int, list, bool)
    failed = Signal(int, int, str)
    finished = Signal(int)


class _MapJob(QRunnable):
    def __init__(self, job_id: int, session: int, index_path: Path):
        super().__init__()
        self.job_id = job_id
        self.session = session
        self.index_path = index_path
        self.cancelled = threading.Event()
        self.signals = _MapSignals()

    def execute(self) -> None:
        raise NotImplementedError

    def run(self) -> None:
        timer = TaskTimer(
            "Indexar colegios para el mapa"
            if isinstance(self, _IndexJob)
            else "Consultar colegios visibles en el mapa"
        )
        try:
            if not self.cancelled.is_set():
                self.execute()
            timer.finish("Cancelada" if self.cancelled.is_set() else "Completada")
        except SearchCancelled:
            timer.finish("Cancelada")
        except (
            DataAccessError,
            OSError,
            sqlite3.Error,
            TypeError,
            ValueError,
        ) as error:
            timer.finish("Cancelada" if self.cancelled.is_set() else "Fallida")
            LOGGER.exception("Could not load offline schools.")
            if not self.cancelled.is_set():
                self.signals.failed.emit(self.session, self.job_id, str(error))
        except Exception:
            timer.finish("Fallida")
            raise
        finally:
            self.signals.finished.emit(self.job_id)


class _IndexJob(_MapJob):
    def __init__(
        self,
        job_id: int,
        session: int,
        index_path: Path,
        database_path: Path,
        use_cases: OfflineDatabaseUseCases,
    ):
        super().__init__(job_id, session, index_path)
        self.database_path = database_path
        self.use_cases = use_cases

    def execute(self) -> None:
        index = SchoolSpatialIndex(self.index_path, create=True)
        try:

            def receive(records: list[dict[str, object]]) -> None:
                if self.cancelled.is_set():
                    raise SearchCancelled()
                index.add_batch(records)

            self.use_cases.stream_schools(
                self.database_path, self.cancelled.is_set, receive
            )
            if self.cancelled.is_set():
                raise SearchCancelled()
            index.finish()
        finally:
            index.close()
        self.signals.indexed.emit(self.session)


class _ViewportJob(_MapJob):
    def __init__(
        self,
        job_id: int,
        session: int,
        index_path: Path,
        bounds: tuple[float, float, float, float],
        limit: int,
    ):
        super().__init__(job_id, session, index_path)
        self.bounds = bounds
        self.limit = limit

    def execute(self) -> None:
        index = SchoolSpatialIndex(self.index_path)
        try:
            details, exceeded = index.visible(
                self.bounds, self.limit, self.cancelled.is_set
            )
        finally:
            index.close()
        if not self.cancelled.is_set():
            self.signals.viewport.emit(self.session, self.job_id, details, exceeded)


class OfflineMapRunner(QObject):
    viewportReceived = Signal(list, bool)
    failed = Signal(str)
    finished = Signal()

    def __init__(
        self, use_cases: OfflineDatabaseUseCases, parent: QObject | None = None
    ):
        super().__init__(parent)
        self._use_cases = use_cases
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)
        self._session = 0
        self._next_job_id = 0
        self._active_session: int | None = None
        self._active_query: int | None = None
        self._ready = False
        self._bounds: tuple[float, float, float, float] | None = None
        self._limit = DEFAULT_VISIBLE_SCHOOL_LIMIT
        self._jobs: dict[int, _MapJob] = {}
        self._directories: dict[int, tempfile.TemporaryDirectory] = {}

    def _submit(self, job: _MapJob) -> None:
        job.signals.indexed.connect(self._indexed)
        job.signals.viewport.connect(self._receive_viewport)
        job.signals.failed.connect(self._failed)
        job.signals.finished.connect(self._finished)
        self._jobs[job.job_id] = job
        self._thread_pool.start(job)

    def _new_job_id(self) -> int:
        self._next_job_id += 1
        return self._next_job_id

    def start(self, database_path: Path) -> None:
        self.cancel()
        self._session += 1
        self._active_session = self._session
        try:
            directory = tempfile.TemporaryDirectory(prefix="eduescale-school-map-")
        except OSError as error:
            LOGGER.exception("Could not create the offline school map index.")
            self.failed.emit(str(error))
            return
        self._directories[self._session] = directory
        self._submit(
            _IndexJob(
                self._new_job_id(),
                self._session,
                Path(directory.name) / "schools.sqlite",
                database_path,
                self._use_cases,
            )
        )

    def set_viewport(self, bounds: tuple[float, float, float, float]) -> None:
        self._bounds = bounds
        for job in self._jobs.values():
            if isinstance(job, _ViewportJob):
                job.cancelled.set()
        self._active_query = None
        if self._ready and self._active_session is not None:
            directory = self._directories[self._active_session]
            job = _ViewportJob(
                self._new_job_id(),
                self._active_session,
                Path(directory.name) / "schools.sqlite",
                bounds,
                self._limit,
            )
            self._active_query = job.job_id
            self._submit(job)

    def set_limit(self, limit: int) -> None:
        if limit == self._limit:
            return
        self._limit = limit
        if self._ready and self._bounds is not None:
            self.set_viewport(self._bounds)

    def cancel(self) -> None:
        self._active_session = None
        self._active_query = None
        self._ready = False
        for job in self._jobs.values():
            job.cancelled.set()
        self._cleanup_directories()

    def _cleanup_directories(self) -> None:
        busy = {job.session for job in self._jobs.values()}
        for session in list(self._directories):
            if session != self._active_session and session not in busy:
                self._directories.pop(session).cleanup()

    def shutdown(self) -> None:
        self.cancel()
        self._thread_pool.waitForDone()
        self._jobs.clear()
        self._cleanup_directories()

    @Slot(int)
    def _indexed(self, session: int) -> None:
        if session == self._active_session:
            self._ready = True
            if self._bounds is not None:
                self.set_viewport(self._bounds)
            else:
                self.finished.emit()

    @Slot(int, int, list, bool)
    def _receive_viewport(
        self, session: int, job_id: int, details: list, exceeded: bool
    ) -> None:
        if session == self._active_session and job_id == self._active_query:
            self.viewportReceived.emit(details, exceeded)
            self.finished.emit()

    @Slot(int, int, str)
    def _failed(self, session: int, job_id: int, details: str) -> None:
        if session == self._active_session and (
            not isinstance(self._jobs.get(job_id), _ViewportJob)
            or job_id == self._active_query
        ):
            self.cancel()
            self.failed.emit(details)

    @Slot(int)
    def _finished(self, job_id: int) -> None:
        self._jobs.pop(job_id, None)
        self._cleanup_directories()
