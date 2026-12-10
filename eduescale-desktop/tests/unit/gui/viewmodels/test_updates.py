import json
import logging
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QByteArray, QObject, Signal
from PySide6.QtNetwork import QNetworkReply

from eduescale.gui.viewmodels import updates


class FakeReply(QObject):
    finished = Signal()

    def __init__(self, payload, error=QNetworkReply.NetworkError.NoError):
        super().__init__()
        self.payload = payload
        self.network_error = error

    def error(self):
        return self.network_error

    def errorString(self):
        return "conexión fallida"

    def readAll(self):
        return QByteArray(json.dumps(self.payload).encode())


@pytest.fixture
def update_model():
    return updates.UpdateViewModel(current_version="0.1.0")


def test_offline_check_does_not_access_network(mocker):
    model = updates.UpdateViewModel(current_version="0.1.0", offline=True)
    get = mocker.patch.object(model._network, "get")
    model.check()
    get.assert_not_called()
    assert not model.busy
    assert "offline" in model.status


def release(version, *, name=None, **extra):
    return {
        "tag_name": f"desktop-v{version}",
        "draft": False,
        "prerelease": False,
        "assets": [
            {"name": name or f"EduEscale-Setup-{version}.exe", "state": "uploaded"}
        ],
        "body": "Novedades de Desktop",
        "html_url": "https://example.invalid/untrusted",
        **extra,
    }


def test_selects_highest_desktop_release_across_pages_and_opens_official_url(
    update_model, mocker, qtbot, caplog
):
    caplog.set_level(logging.INFO, logger="eduescale.task_timings")
    first = FakeReply([{"tag_name": "vial-peru"}] * 99 + [release("0.2.0")])
    second = FakeReply(
        [
            release("0.10.0"),
            release("0.11.0", prerelease=True),
            release("0.12.0", name="peru.tar"),
            release("0.13.0", draft=True),
        ]
    )
    get = mocker.patch.object(update_model._network, "get", side_effect=[first, second])
    opened = []
    mocker.patch.object(
        updates,
        "QDesktopServices",
        SimpleNamespace(openUrl=lambda url: opened.append(url.toString()) or True),
    )

    with qtbot.waitSignal(update_model.stateChanged, timeout=5000):
        update_model.check()
    assert update_model.busy
    with qtbot.assertNotEmitted(update_model.stateChanged):
        update_model.check()
    assert get.call_count == 1
    with qtbot.assertNotEmitted(update_model.stateChanged):
        first.finished.emit()
    assert not [r for r in caplog.records if r.name == "eduescale.task_timings"]
    assert update_model.busy
    assert get.call_count == 2
    with qtbot.waitSignal(update_model.stateChanged, timeout=5000):
        second.finished.emit()

    assert not update_model.busy
    timing = [r for r in caplog.records if r.name == "eduescale.task_timings"]
    assert len(timing) == 1 and timing[0].task_outcome == "Completada"
    assert update_model.available
    assert "0.10.0" in update_model.status
    assert update_model.notes == "Novedades de Desktop"
    update_model.openRelease()
    assert opened == [
        "https://github.com/2025je/eduescale/releases/tag/desktop-v0.10.0"
    ]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ([{"tag_name": "vial-peru"}], "No hay versiones"),
        ([release("0.1.0")], "última versión"),
        ([release("0.0.9")], "última versión"),
    ],
)
def test_no_update_does_not_offer_a_download(
    update_model, mocker, qtbot, payload, message
):
    reply = FakeReply(payload)
    mocker.patch.object(update_model._network, "get", return_value=reply)
    update_model.check()
    with qtbot.waitSignal(update_model.stateChanged, timeout=5000):
        reply.finished.emit()

    assert not update_model.busy
    assert not update_model.available
    assert message in update_model.status


@pytest.mark.parametrize(
    "reply",
    [
        FakeReply([], QNetworkReply.NetworkError.TimeoutError),
        FakeReply({"message": "invalid response"}),
    ],
)
def test_reports_network_and_invalid_response_errors(
    update_model, mocker, qtbot, reply
):
    mocker.patch.object(update_model._network, "get", return_value=reply)
    update_model.check()
    with qtbot.waitSignal(update_model.stateChanged, timeout=5000):
        reply.finished.emit()

    assert not update_model.busy
    assert not update_model.available
    assert update_model.status
    assert "última versión" not in update_model.status


def test_browser_failure_is_reported(update_model, mocker, qtbot):
    reply = FakeReply([release("0.2.0")])
    mocker.patch.object(update_model._network, "get", return_value=reply)
    mocker.patch.object(
        updates, "QDesktopServices", SimpleNamespace(openUrl=lambda _url: False)
    )
    update_model.check()
    with qtbot.waitSignal(update_model.stateChanged, timeout=5000):
        reply.finished.emit()

    with qtbot.waitSignal(update_model.stateChanged, timeout=5000):
        update_model.openRelease()

    assert update_model.available
    assert "No se pudo abrir" in update_model.status
