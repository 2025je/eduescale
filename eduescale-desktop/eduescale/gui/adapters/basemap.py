import logging
import threading
from pathlib import Path

from PySide6.QtCore import Property, QObject, QRunnable, QThreadPool, Signal, Slot
from PySide6.QtWebEngineCore import (
    QWebEngineUrlRequestInfo,
    QWebEngineUrlRequestInterceptor,
)

from eduescale.application.errors import SearchCancelled
from eduescale.gui.adapters.basemap_scheme import (
    BASE_URL,
    SCHEME,
    BasemapSchemeHandler,
)
from eduescale.gui.adapters.road_tiles import RoadTileProvider
from eduescale.gui.services.task_timings import TaskTimer
from eduescale.infrastructure.basemap.downloader import (
    DEFAULT_MAX_ZOOM,
    MAX_MAX_ZOOM,
    MIN_MAX_ZOOM,
    BasemapFiles,
    download_basemap,
)

LOGGER = logging.getLogger(__name__)


class _OfflineRequestInterceptor(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info: QWebEngineUrlRequestInfo) -> None:
        if info.requestUrl().scheme().lower() not in {
            "qrc",
            "file",
            "data",
            "blob",
            "about",
            SCHEME,
        }:
            info.block(True)


class _DownloadSignals(QObject):
    progress = Signal(int, int)
    completed = Signal()
    failed = Signal(str)
    finished = Signal()


class _DownloadJob(QRunnable):
    def __init__(self, files: BasemapFiles, max_zoom: int):
        super().__init__()
        self.files = files
        self.max_zoom = max_zoom
        self.cancelled = threading.Event()
        self.signals = _DownloadSignals()

    def run(self) -> None:
        timer = TaskTimer("Descargar mapa base offline")
        try:
            download_basemap(
                self.files,
                self.cancelled.is_set,
                self.signals.progress.emit,
                max_zoom=self.max_zoom,
            )
        except SearchCancelled:
            timer.finish("Cancelada")
        except Exception as error:
            timer.finish("Fallida")
            LOGGER.exception("Could not download the offline basemap.")
            self.signals.failed.emit(str(error))
        else:
            timer.finish("Completada")
            self.signals.completed.emit()
        finally:
            self.signals.finished.emit()


class BasemapManager(QObject):
    stateChanged = Signal()
    downloadCompleted = Signal()

    def __init__(
        self,
        data_directory: Path,
        parent: QObject | None = None,
        *,
        offline: bool = False,
    ):
        super().__init__(parent)
        self._offline = offline
        self._interceptors: list[_OfflineRequestInterceptor] = []
        self._files = BasemapFiles(data_directory / "basemap")
        self._handlers: list[BasemapSchemeHandler] = []
        self._road_tiles: RoadTileProvider | None = None
        self._pool = QThreadPool(self)
        self._job: _DownloadJob | None = None
        self._busy = False
        self._done = 0
        self._total = 0
        self._error = ""

    @Property(bool, notify=stateChanged)
    def available(self) -> bool:
        return self._files.is_complete()

    @Property(bool, constant=True)
    def offlineMode(self) -> bool:
        return self._offline

    @Property(int, notify=stateChanged)
    def downloadedMaxZoom(self) -> int:
        return self._files.max_zoom() if self.available else 0

    @Property(int, constant=True)
    def minMaxZoom(self) -> int:
        return MIN_MAX_ZOOM

    @Property(int, constant=True)
    def maxMaxZoom(self) -> int:
        return MAX_MAX_ZOOM

    @Property(int, constant=True)
    def defaultMaxZoom(self) -> int:
        return DEFAULT_MAX_ZOOM

    @Property(bool, notify=stateChanged)
    def busy(self) -> bool:
        return self._busy

    @Property(float, notify=stateChanged)
    def progress(self) -> float:
        return self._done / self._total if self._total else 0

    @Property(bool, notify=stateChanged)
    def indeterminate(self) -> bool:
        return self._busy and not self._total

    @Property(str, notify=stateChanged)
    def error(self) -> str:
        return self._error

    @Property(str, notify=stateChanged)
    def baseUrl(self) -> str:
        return BASE_URL if self.available else ""

    def set_road_tiles(self, provider: RoadTileProvider) -> None:
        """Las teselas viales se sirven por el mismo esquema que el mapa base."""
        self._road_tiles = provider

    @Slot(QObject)
    def installOn(self, profile: QObject) -> None:
        handler = BasemapSchemeHandler(
            self._files.directory, self, road_tiles=self._road_tiles
        )
        profile.installUrlSchemeHandler(SCHEME.encode(), handler)  # type: ignore[attr-defined]
        self._handlers.append(handler)
        if self._offline:
            interceptor = _OfflineRequestInterceptor(self)
            profile.setUrlRequestInterceptor(interceptor)  # type: ignore[attr-defined]
            self._interceptors.append(interceptor)

    @Slot(int)
    def download(self, max_zoom: int = DEFAULT_MAX_ZOOM) -> None:
        if self._busy:
            return
        if self._offline:
            self._error = "La descarga no está disponible en modo offline."
            self.stateChanged.emit()
            return
        job = _DownloadJob(self._files, min(max(max_zoom, MIN_MAX_ZOOM), MAX_MAX_ZOOM))
        job.signals.progress.connect(self._set_progress)
        job.signals.completed.connect(self.downloadCompleted)
        job.signals.failed.connect(self._failed)
        job.signals.finished.connect(self._finished)
        self._job = job
        self._busy = True
        self._done = 0
        self._total = 0
        self._error = ""
        self.stateChanged.emit()
        self._pool.start(job)

    @Slot()
    def cancel(self) -> None:
        if self._job is not None:
            self._job.cancelled.set()

    @Slot(int, int)
    def _set_progress(self, done: int, total: int) -> None:
        self._done = done
        self._total = total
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
        self.cancel()
        self._pool.waitForDone()
