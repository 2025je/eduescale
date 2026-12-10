from PySide6.QtCore import QByteArray, QObject, QUrl
from PySide6.QtWebEngineCore import QWebEngineUrlRequestJob
from shiboken6 import delete

from eduescale.gui.adapters.basemap_scheme import BasemapSchemeHandler


class RequestJob(QObject):
    def __init__(self, url):
        super().__init__()
        self.url = QUrl(url)
        self.error = None
        self.headers = None
        self.content_type = None
        self.buffer = None

    def requestUrl(self):
        return self.url

    def fail(self, error):
        self.error = error

    def setAdditionalResponseHeaders(self, headers):
        self.headers = headers

    def reply(self, content_type, buffer):
        self.content_type = content_type
        self.buffer = buffer


def test_handler_serves_range_with_cors_and_releases_buffer(tmp_path):
    (tmp_path / "peru.pmtiles").write_bytes(b"0123456789")
    handler = BasemapSchemeHandler(tmp_path)
    job = RequestJob("eduescale-map://basemap/peru.pmtiles?offset=2&length=4")

    handler.requestStarted(job)

    assert job.error is None
    assert job.content_type == b"application/octet-stream"
    assert job.headers == {QByteArray(b"Access-Control-Allow-Origin"): QByteArray(b"*")}
    assert bytes(job.buffer.readAll()) == b"2345"
    assert len(handler._buffers) == 1
    delete(job)
    assert not handler._buffers


def test_handler_serves_road_tiles_from_provider(tmp_path):
    from PySide6.QtCore import Signal

    class Provider(QObject):
        finished = Signal(int, object)

        def request(self, z, x, y):
            self.asked = (z, x, y)
            return 7

    provider = Provider()
    handler = BasemapSchemeHandler(tmp_path, road_tiles=provider)
    job = RequestJob("eduescale-map://roads/10/300/500.mvt")
    handler.requestStarted(job)
    assert provider.asked == (10, 300, 500)
    assert job.buffer is None

    provider.finished.emit(7, b"tile")
    assert job.error is None
    assert bytes(job.buffer.readAll()) == b"tile"

    bad = RequestJob("eduescale-map://roads/oops")
    handler.requestStarted(bad)
    assert bad.error == QWebEngineUrlRequestJob.Error.UrlNotFound

    missing = RequestJob("eduescale-map://roads/1/2/3.mvt")
    provider.finished.emit(8, None)
    handler.requestStarted(missing)
    assert missing.error is None


def test_handler_rejects_missing_or_unsafe_resources(tmp_path):
    handler = BasemapSchemeHandler(tmp_path)
    for url in (
        "eduescale-map://basemap/missing.pmtiles",
        "eduescale-map://basemap/%2e%2e/secret.txt",
    ):
        job = RequestJob(url)
        handler.requestStarted(job)
        assert job.error == QWebEngineUrlRequestJob.Error.UrlNotFound
        assert job.buffer is None
