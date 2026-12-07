import threading

import pytest
from PySide6.QtCore import QObject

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
