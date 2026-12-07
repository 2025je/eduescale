import logging

from PySide6.QtCore import QObject, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from eduescale.gui.viewmodels.school_finder import SchoolFinderViewModel

LOGGER = logging.getLogger(__name__)


class SystemTrayController(QObject):
    def __init__(
        self, application: QApplication, view_model: SchoolFinderViewModel
    ) -> None:
        super().__init__(application)
        self._application = application
        self._view_model = view_model
        self._window: QQuickWindow | None = None
        self._quitting = False
        self._shutdown = False
        self._menu = QMenu()
        self._menu.addAction("Mostrar EduEscale", self.show_window)
        self._menu.addAction("Salir", self.quit)
        self._tray = QSystemTrayIcon(application.windowIcon(), self)
        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._activated)
        self._tray.messageClicked.connect(self.show_window)
        view_model.stateChanged.connect(self._update_tooltip)
        view_model.schoolSearchCompleted.connect(self._search_completed)
        view_model.schoolSearchStopped.connect(self._search_stopped)
        application.aboutToQuit.connect(self.shutdown)
        application.setQuitOnLastWindowClosed(False)
        self._update_tooltip()
        self._tray.show()

    def set_window(self, window: QQuickWindow) -> None:
        self._window = window

    @Slot(result=bool)
    def hideToTray(self) -> bool:
        if self._quitting or self._window is None or not self._tray.isVisible():
            return False
        self._window.hide()
        return True

    @Slot()
    def show_window(self) -> None:
        if self._window is not None:
            self._window.showNormal()
            self._window.raise_()
            self._window.requestActivate()

    @Slot()
    def quit(self) -> None:
        self._quitting = True
        self._application.quit()

    @Slot()
    def shutdown(self) -> None:
        if not self._shutdown:
            self._shutdown = True
            self._view_model.shutdown()
            self._tray.hide()

    @Slot(QSystemTrayIcon.ActivationReason)
    def _activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_window()

    @Slot()
    def _update_tooltip(self) -> None:
        message = (
            str(self._view_model.property("progressMessage"))
            if self._view_model.property("operationRunning")
            or self._view_model.property("exportRunning")
            else "EduEscale"
        )
        self._tray.setToolTip(message[:127])

    @Slot()
    def _search_completed(self) -> None:
        self._notify(
            "Búsqueda completada", str(self._view_model.property("statusText"))
        )

    @Slot(str)
    def _search_stopped(self, reason: str) -> None:
        if reason == "failed":
            self._notify(
                "No se pudo completar la búsqueda",
                str(self._view_model.property("statusText")),
            )

    def _notify(self, title: str, message: str) -> None:
        if self._window is not None and (
            not self._window.isVisible()
            or self._window.visibility() == QQuickWindow.Visibility.Minimized
        ):
            if QSystemTrayIcon.supportsMessages():
                self._tray.showMessage(title, message)
            else:
                LOGGER.info("System tray notifications are not supported: %s", title)


def create_system_tray(
    application: QGuiApplication, view_model: SchoolFinderViewModel
) -> SystemTrayController | None:
    if not QSystemTrayIcon.isSystemTrayAvailable():
        LOGGER.warning("System tray unavailable; the window will close normally.")
        return None
    if not isinstance(application, QApplication):
        raise TypeError("System tray requires QApplication.")
    return SystemTrayController(application, view_model)
