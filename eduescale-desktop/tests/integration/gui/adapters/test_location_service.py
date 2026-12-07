import gc
import subprocess
from threading import Event

import pytest

from eduescale.application.errors import LocationFetchError
from eduescale.gui.adapters import location_provider
from eduescale.gui.adapters.location_service import LocationService


def test_caches_loaded_locations(qtbot):
    class Provider:
        def __init__(self):
            self.calls = []

        def fetch(self, kind, parent_code):
            self.calls.append((kind, parent_code))
            return [("01", "Lima")]

    provider = Provider()
    service = LocationService(provider)
    try:
        with qtbot.waitSignal(service.loaded, timeout=5000) as loaded:
            service.load("regions")
        assert loaded.args == ["regions", "", [("01", "Lima")]]

        with qtbot.waitSignal(service.loaded, timeout=5000) as cached:
            service.load("regions")

        assert cached.args == loaded.args
        assert service._cache[("regions", "")] == (("01", "Lima"),)
        assert provider.calls == [("regions", "")]
    finally:
        service.shutdown()


def test_suppresses_duplicate_requests_while_loading(qtbot):
    class BlockingProvider:
        def __init__(self):
            self.calls = []
            self.started = Event()
            self.release = Event()

        def fetch(self, kind, parent_code):
            self.calls.append((kind, parent_code))
            self.started.set()
            self.release.wait(5)
            return [("01", "Lima")]

    provider = BlockingProvider()
    service = LocationService(provider)
    try:
        service.load("regions")
        qtbot.waitUntil(provider.started.is_set, timeout=5000)
        with qtbot.assertNotEmitted(service.loaded):
            service.load("regions")
        assert provider.calls == [("regions", "")]

        with qtbot.waitSignal(service.loaded, timeout=5000) as loaded:
            provider.release.set()
        assert loaded.args == ["regions", "", [("01", "Lima")]]
    finally:
        provider.release.set()
        service.shutdown()


def test_failed_location_request_can_be_retried(qtbot):
    class FailingOnceProvider:
        def __init__(self):
            self.calls = 0

        def fetch(self, kind, parent_code):
            self.calls += 1
            if self.calls == 1:
                raise ValueError("respuesta temporal inválida")
            return [("01", "Lima")]

    provider = FailingOnceProvider()
    service = LocationService(provider)
    try:
        with qtbot.waitSignal(service.failed, timeout=5000) as failed:
            service.load("regions")
        assert failed.args == ["regions", "", "respuesta temporal inválida"]

        with qtbot.waitSignal(service.loaded, timeout=5000) as loaded:
            service.load("regions")
        assert loaded.args == ["regions", "", [("01", "Lima")]]
        assert provider.calls == 2
    finally:
        service.shutdown()


def test_repeated_location_requests_and_shutdown(qtbot):
    class Provider:
        def fetch(self, kind, parent_code):
            return [("01", "Lima")]

    for _ in range(40):
        service = LocationService(Provider())
        try:
            with qtbot.waitSignal(service.loaded, timeout=5000) as loaded:
                service.load("regions")
            assert loaded.args == ["regions", "", [("01", "Lima")]]
        finally:
            service.shutdown()
        del service
        qtbot.wait(1)
        gc.collect()


@pytest.mark.parametrize(
    ("kind", "parent"),
    [
        ("regions", ""),
        ("provinces", "15"),
        ("districts", "1501"),
    ],
)
def test_escale_provider_dispatches_location_requests(mocker, kind, parent):
    fetch = mocker.patch.object(
        location_provider,
        "run_downloader",
        return_value=subprocess.CompletedProcess([], 0, '[["01","Lima"]]', ""),
    )
    assert location_provider.ESCALELocationProvider().fetch(kind, parent) == [
        ("01", "Lima")
    ]
    fetch.assert_called_once_with(["--locations", kind, "--parent-code", parent])


def test_escale_provider_reports_worker_failures_and_invalid_data(mocker):
    run = mocker.patch.object(
        location_provider,
        "run_downloader",
        return_value=subprocess.CompletedProcess([], 1, "", "error ESCALE"),
    )
    with pytest.raises(LocationFetchError, match="error ESCALE"):
        location_provider.ESCALELocationProvider().fetch("districts", "1501")
    run.return_value = subprocess.CompletedProcess([], 0, "invalid", "")
    with pytest.raises(LocationFetchError, match="ubicaciones no válidas"):
        location_provider.ESCALELocationProvider().fetch("districts", "1501")
    with pytest.raises(ValueError, match="Tipo de ubicación desconocido"):
        location_provider.ESCALELocationProvider().fetch("unknown", "")
