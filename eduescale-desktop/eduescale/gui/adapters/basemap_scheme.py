import re
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject
from PySide6.QtWebEngineCore import (
    QWebEngineUrlRequestJob,
    QWebEngineUrlScheme,
    QWebEngineUrlSchemeHandler,
)

from eduescale.gui.adapters.road_tiles import RoadTileProvider
from eduescale.infrastructure.basemap.resources import read_url

SCHEME = "eduescale-map"
BASE_URL = f"{SCHEME}://basemap"
ROADS_HOST = "roads"
_ROAD_TILE_PATH = re.compile(r"/(\d{1,2})/(\d{1,7})/(\d{1,7})\.mvt")


def register_basemap_scheme() -> None:
    """Register the scheme; Qt requires this before the application is created."""
    scheme = QWebEngineUrlScheme(SCHEME.encode())
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    scheme.setFlags(
        QWebEngineUrlScheme.Flag.SecureScheme
        | QWebEngineUrlScheme.Flag.LocalAccessAllowed
        | QWebEngineUrlScheme.Flag.CorsEnabled
        | QWebEngineUrlScheme.Flag.FetchApiAllowed
    )
    QWebEngineUrlScheme.registerScheme(scheme)


class BasemapSchemeHandler(QWebEngineUrlSchemeHandler):
    """Serve the downloaded basemap files to the map page without a network server."""

    def __init__(
        self,
        directory: Path,
        parent: QObject | None = None,
        road_tiles: RoadTileProvider | None = None,
    ):
        super().__init__(parent)
        self._directory = directory
        self._buffers: set[QBuffer] = set()
        self._road_tiles = road_tiles
        self._road_jobs: dict[int, QWebEngineUrlRequestJob] = {}
        if road_tiles is not None:
            road_tiles.finished.connect(self._road_tile_ready)

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:
        url = job.requestUrl()
        if url.host() == ROADS_HOST:
            self._request_road_tile(job, url.path())
            return
        resource = read_url(self._directory, url.toString())
        if resource is None:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        data, content_type = resource
        self._reply(job, data, content_type)

    def _request_road_tile(self, job: QWebEngineUrlRequestJob, path: str) -> None:
        match = _ROAD_TILE_PATH.fullmatch(path)
        if match is None or self._road_tiles is None:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        token = self._road_tiles.request(*(int(part) for part in match.groups()))
        self._road_jobs[token] = job
        job.destroyed.connect(lambda *_, key=token: self._road_jobs.pop(key, None))

    def _road_tile_ready(self, token: int, data: bytes | None) -> None:
        job = self._road_jobs.pop(token, None)
        if job is None:
            return
        if data is None:
            job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)
        else:
            self._reply(job, data, "application/x-protobuf")

    def _reply(
        self, job: QWebEngineUrlRequestJob, data: bytes, content_type: str
    ) -> None:
        buffer = QBuffer(job)
        buffer.setData(QByteArray(data))
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self._buffers.add(buffer)
        buffer.destroyed.connect(lambda *_, item=buffer: self._buffers.discard(item))
        job.setAdditionalResponseHeaders(
            {QByteArray(b"Access-Control-Allow-Origin"): QByteArray(b"*")}
        )
        job.reply(content_type.encode(), buffer)
