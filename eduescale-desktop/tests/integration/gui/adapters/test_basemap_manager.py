import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from PySide6.QtCore import QObject, QUrl
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile

from eduescale.application.errors import SearchCancelled
from eduescale.gui.adapters.basemap import BasemapManager
from eduescale.gui.adapters.basemap_scheme import BASE_URL, SCHEME


def test_manager_installs_scheme_handler(tmp_path):
    class Profile(QObject):
        def installUrlSchemeHandler(self, scheme, handler):
            self.scheme = scheme
            self.handler = handler

    manager = BasemapManager(tmp_path)
    profile = Profile()
    manager.installOn(profile)
    assert profile.scheme == SCHEME.encode()
    assert profile.handler.parent() is manager
    manager.shutdown()


def test_offline_manager_blocks_remote_requests_and_downloads(tmp_path, mocker):
    class Profile(QObject):
        def installUrlSchemeHandler(self, scheme, handler):
            self.handler = handler

        def setUrlRequestInterceptor(self, interceptor):
            self.interceptor = interceptor

    manager = BasemapManager(tmp_path, offline=True)
    profile = Profile()
    manager.installOn(profile)
    for url, blocked in [
        ("https://example.invalid/map", True),
        ("http://127.0.0.1/map", True),
        ("wss://example.invalid/socket", True),
        ("qrc:/eduescale/map.html", False),
        (BASE_URL + "/peru.pmtiles", False),
    ]:
        info = mocker.Mock()
        info.requestUrl.return_value = QUrl(url)
        profile.interceptor.interceptRequest(info)
        if blocked:
            info.block.assert_called_once_with(True)
        else:
            info.block.assert_not_called()
    download = mocker.patch("eduescale.gui.adapters.basemap.download_basemap")
    manager.download()
    download.assert_not_called()
    assert not manager.busy
    assert "offline" in manager.error
    manager.shutdown()


def test_offline_interceptor_blocks_real_webengine_requests(tmp_path, qtbot):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/map"
    try:
        for offline in (False, True):
            profile = QWebEngineProfile()
            manager = BasemapManager(tmp_path, offline=offline)
            manager.installOn(profile)
            page = QWebEnginePage(profile)
            before = requests.count("/map")
            page.setHtml(
                f"<script>fetch('{url}').then(() => document.title = 'allowed')"
                ".catch(() => document.title = 'blocked')</script>",
                QUrl(url),
            )
            qtbot.waitUntil(
                lambda page=page: page.title() in {"allowed", "blocked"}, timeout=10000
            )
            assert page.title() == ("blocked" if offline else "allowed")
            assert requests.count("/map") == before + (0 if offline else 1)
            page.deleteLater()
            profile.deleteLater()
            manager.shutdown()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_manager_downloads_map_and_reports_progress(tmp_path, mocker, qtbot):
    started = threading.Event()
    release = threading.Event()

    def download(files, cancelled, progress, *, max_zoom):
        started.set()
        if not release.wait(5):
            raise TimeoutError("test did not release download")
        assert not cancelled()
        assert max_zoom == 14
        files.directory.mkdir(parents=True)
        files.pmtiles.write_bytes(b"map")
        files.manifest.write_text('{"max_zoom":14}', encoding="utf-8")
        progress(5, 10)
        progress(10, 10)

    download_mock = mocker.patch(
        "eduescale.gui.adapters.basemap.download_basemap", side_effect=download
    )
    manager = BasemapManager(tmp_path)
    try:
        manager.download(99)
        assert started.wait(5)
        assert manager.busy
        assert manager.indeterminate
        manager.download(4)
        release.set()
        qtbot.waitUntil(lambda: not manager.busy, timeout=5000)
        assert download_mock.call_count == 1
        assert manager.available
        assert manager.baseUrl == BASE_URL
        assert manager.downloadedMaxZoom == 14
        assert manager.progress == 1
        assert not manager.error
    finally:
        release.set()
        manager.shutdown()


@pytest.mark.parametrize("cancel", [False, True])
def test_manager_reports_error_or_cancellation(tmp_path, mocker, qtbot, cancel):
    started = threading.Event()
    release = threading.Event()

    def download(files, cancelled, progress, *, max_zoom):
        started.set()
        if not release.wait(5):
            raise TimeoutError("test did not release download")
        if cancelled():
            raise SearchCancelled
        raise OSError("map unavailable")

    mocker.patch(
        "eduescale.gui.adapters.basemap.download_basemap", side_effect=download
    )
    manager = BasemapManager(tmp_path)
    completed = []
    manager.downloadCompleted.connect(lambda: completed.append(True))
    try:
        manager.download()
        assert started.wait(5)
        if cancel:
            manager.cancel()
        release.set()
        qtbot.waitUntil(lambda: not manager.busy, timeout=5000)
        assert manager.error == ("" if cancel else "map unavailable")
        assert not manager.available
        assert not completed
    finally:
        release.set()
        manager.shutdown()
