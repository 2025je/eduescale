from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject
from PySide6.QtWebEngineCore import (
    QWebEngineUrlRequestJob,
    QWebEngineUrlScheme,
    QWebEngineUrlSchemeHandler,
)

from eduescale.infrastructure.basemap.resources import read_url

SCHEME = "eduescale-map"
BASE_URL = f"{SCHEME}://basemap"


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

    def __init__(self, directory: Path, parent: QObject | None = None):
        super().__init__(parent)
        self._directory = directory
        self._buffers: set[QBuffer] = set()

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:
        resource = read_url(self._directory, job.requestUrl().toString())
        if resource is None:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        data, content_type = resource
        buffer = QBuffer(job)
        buffer.setData(QByteArray(data))
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self._buffers.add(buffer)
        buffer.destroyed.connect(lambda *_, item=buffer: self._buffers.discard(item))
        job.setAdditionalResponseHeaders(
            {QByteArray(b"Access-Control-Allow-Origin"): QByteArray(b"*")}
        )
        job.reply(content_type.encode(), buffer)
