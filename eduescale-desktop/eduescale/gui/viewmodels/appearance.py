import logging

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QGuiApplication

from eduescale.gui.services.preferences import DesktopPreferencesPort

LOGGER = logging.getLogger(__name__)


class AppearanceViewModel(QObject):
    darkThemeChanged = Signal()
    themeModeChanged = Signal()
    errorRaised = Signal(str, str)

    def __init__(
        self,
        preferences: DesktopPreferencesPort,
        parent: QObject | None = None,
        *,
        initial_theme: str | None = None,
    ):
        super().__init__(parent)
        self._preferences = preferences
        if initial_theme is not None and initial_theme not in (
            "system",
            "light",
            "dark",
        ):
            raise ValueError(f"Tema no válido: {initial_theme}")
        self.theme_mode = (
            initial_theme if initial_theme is not None else preferences.theme_mode()
        )
        self.dark_theme = self._effective_dark_theme()
        application = QGuiApplication.instance()
        if isinstance(application, QGuiApplication):
            application.styleHints().colorSchemeChanged.connect(
                self._system_color_scheme_changed
            )

    @staticmethod
    def _system_prefers_dark_theme() -> bool:
        application = QGuiApplication.instance()
        return (
            isinstance(application, QGuiApplication)
            and application.styleHints().colorScheme() == Qt.ColorScheme.Dark
        )

    def _effective_dark_theme(self) -> bool:
        if self.theme_mode == "dark":
            return True
        if self.theme_mode == "light":
            return False
        return self._system_prefers_dark_theme()

    def _system_color_scheme_changed(self, *_args: object) -> None:
        if self.theme_mode != "system":
            return
        dark_theme = self._system_prefers_dark_theme()
        if dark_theme != self.dark_theme:
            self.dark_theme = dark_theme
            self.darkThemeChanged.emit()

    def set_theme_mode(self, theme_mode: str) -> None:
        if theme_mode not in ("system", "light", "dark"):
            LOGGER.error("Ignoring invalid theme mode %r.", theme_mode)
            self.errorRaised.emit("Tema no válido", "Elige Sistema, Claro u Oscuro.")
            return
        if self.theme_mode == theme_mode:
            return
        old_dark_theme = self.dark_theme
        settings_saved = self._preferences.save_theme_mode(theme_mode)
        self.theme_mode = theme_mode
        self.dark_theme = self._effective_dark_theme()
        self.themeModeChanged.emit()
        if self.dark_theme != old_dark_theme:
            self.darkThemeChanged.emit()
        if not settings_saved:
            LOGGER.error("Could not save the selected appearance mode.")
            self.errorRaised.emit(
                "No se pudo guardar el tema",
                "La preferencia se aplicó, pero no se pudo guardar para la próxima vez.",
            )
