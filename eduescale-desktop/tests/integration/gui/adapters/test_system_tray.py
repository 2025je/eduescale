import importlib
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import Property, QObject, Signal
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QSystemTrayIcon

from eduescale.gui.adapters import system_tray


@pytest.fixture(autouse=True)
def restore_application_state(qapp, qtbot):
    quit_on_close = qapp.quitOnLastWindowClosed()
    existing = set(qapp.findChildren(system_tray.SystemTrayController))
    yield
    for controller in qapp.findChildren(system_tray.SystemTrayController):
        if controller not in existing:
            controller.shutdown()
            controller.deleteLater()
    qapp.setQuitOnLastWindowClosed(quit_on_close)
    qtbot.wait(1)


class FakeModel(QObject):
    stateChanged = Signal()
    schoolSearchCompleted = Signal()
    schoolSearchStopped = Signal(str)

    def __init__(self):
        super().__init__()
        self.message = "Buscando 4 de 10"
        self.running = True
        self.shutdown_count = 0

    progressMessage = Property(str, lambda self: self.message, notify=stateChanged)
    operationRunning = Property(bool, lambda self: self.running, notify=stateChanged)
    exportRunning = Property(bool, lambda self: False, notify=stateChanged)
    statusText = Property(str, lambda self: "10 colegios", notify=stateChanged)

    def shutdown(self):
        self.shutdown_count += 1


class FakeTray(QObject):
    activated = Signal(object)
    messageClicked = Signal()
    ActivationReason = QSystemTrayIcon.ActivationReason

    def __init__(self, icon, parent):
        super().__init__(parent)
        self.visible = False
        self.tooltip = ""
        self.messages = []

    def setContextMenu(self, menu):
        self.menu = menu

    def setToolTip(self, text):
        self.tooltip = text

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False

    def isVisible(self):
        return self.visible

    def showMessage(self, title, text):
        self.messages.append((title, text))

    @staticmethod
    def supportsMessages():
        return True

    @staticmethod
    def isSystemTrayAvailable():
        return False


def test_tray_preserves_background_work_and_restores_window(qapp, qtbot, monkeypatch):
    monkeypatch.setattr(system_tray, "QSystemTrayIcon", FakeTray)
    model = FakeModel()
    controller = system_tray.SystemTrayController(qapp, model)
    window = QQuickWindow()
    controller.set_window(window)
    window.show()
    qtbot.waitUntil(window.isVisible)
    assert controller._tray.tooltip == "Buscando 4 de 10"

    assert controller.hideToTray()
    assert not window.isVisible()
    assert model.shutdown_count == 0
    model.schoolSearchCompleted.emit()
    assert controller._tray.messages == [("Búsqueda completada", "10 colegios")]
    controller._tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    qtbot.waitUntil(window.isVisible)
    model.schoolSearchCompleted.emit()
    assert len(controller._tray.messages) == 1
    window.showMinimized()
    qtbot.waitUntil(lambda: window.visibility() == QQuickWindow.Visibility.Minimized)
    model.schoolSearchStopped.emit("failed")
    assert controller._tray.messages[-1] == (
        "No se pudo completar la búsqueda",
        "10 colegios",
    )
    controller._tray.messageClicked.emit()
    qtbot.waitUntil(lambda: window.visibility() != QQuickWindow.Visibility.Minimized)

    model.running = False
    model.stateChanged.emit()
    assert controller._tray.tooltip == "EduEscale"
    controller.shutdown()
    controller.shutdown()
    assert model.shutdown_count == 1
    assert not controller._tray.isVisible()
    window.close()


def test_missing_tray_keeps_normal_window_lifecycle(qapp, monkeypatch, caplog):
    monkeypatch.setattr(system_tray, "QSystemTrayIcon", FakeTray)
    assert system_tray.create_system_tray(qapp, FakeModel()) is None
    assert "System tray unavailable" in caplog.text


def test_tray_exit_requests_quit_and_cleans_up_once(qapp, qtbot, monkeypatch):
    monkeypatch.setattr(system_tray, "QSystemTrayIcon", FakeTray)
    quit_calls = []
    monkeypatch.setattr(qapp, "quit", lambda: quit_calls.append(True))
    model = FakeModel()
    controller = system_tray.SystemTrayController(qapp, model)
    controller.set_window(QQuickWindow())
    controller.quit()
    assert quit_calls == [True]
    assert not controller.hideToTray()
    with qtbot.waitSignal(qapp.aboutToQuit):
        qapp.aboutToQuit.emit()
    controller.shutdown()
    assert model.shutdown_count == 1
    assert not controller._tray.isVisible()


def test_qml_clipboard_and_close_to_tray(qapp, qtbot, qtlog, monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[4]))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pytest",
            "qrc:/eduescale/gui/qml/Main.qml",
            str(tmp_path / "settings.ini"),
        ],
    )
    common = importlib.import_module("tests.integration.gui.qml.qml_smoke_common")
    window = common.window
    view_model = common.view_model
    monkeypatch.setattr(system_tray, "QSystemTrayIcon", FakeTray)
    controller = system_tray.SystemTrayController(qapp, view_model)
    controller.set_window(window)
    assert window.setProperty("trayController", controller)
    assert window.setProperty("workflowStep", common.WorkflowStep.RESULTS)
    assert window.setProperty(
        "selectedSchoolDetails",
        {
            "schoolId": "school",
            "nombre": "Colegio Ejemplo",
            "direccion": "Av. Principal",
            "latitud": -12.1,
            "longitud": -77.2,
        },
    )
    qtbot.waitUntil(lambda: common.school_details_card.property("visible"))
    common.child("copySchoolAddressButton").click()
    assert qapp.clipboard().text() == "Av. Principal"
    toggle = common.child("schoolQrToggle")
    assert not toggle.property("checked")
    toggle.click()
    for name, expected in (
        ("copySchoolCoordinatesButton", "-12.1, -77.2"),
        (
            "copyGoogleMapsLinkButton",
            "https://www.google.com/maps/search/?api=1&query=-12.1,-77.2",
        ),
        ("copyWazeLinkButton", "https://waze.com/ul?ll=-12.1,-77.2&navigate=yes"),
    ):
        common.child(name).click()
        assert qapp.clipboard().text() == expected

    shutdown_calls = []
    original_shutdown = view_model.shutdown

    def shutdown():
        shutdown_calls.append(True)
        original_shutdown()

    monkeypatch.setattr(view_model, "shutdown", shutdown)
    assert not window.close()
    qtbot.waitUntil(lambda: not window.isVisible())
    assert not shutdown_calls
    controller.show_window()
    qtbot.waitUntil(window.isVisible)
    controller._tray.hide()
    assert window.close()
    assert shutdown_calls == [True]
    monkeypatch.setattr(view_model, "shutdown", lambda: shutdown_calls.append(True))
    assert window.setProperty("trayController", None)
    window.show()
    qtbot.waitUntil(window.isVisible)
    assert window.close()
    assert shutdown_calls == [True, True]
    assert not any(
        'Parameter "close" is not declared' in record.message
        for record in qtlog.records
    )
