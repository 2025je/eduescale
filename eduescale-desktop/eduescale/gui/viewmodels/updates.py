import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from packaging.version import Version
from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from eduescale.application.export_policy import eduescale_application_version
from eduescale.gui.services.task_timings import TaskTimer

LOGGER = logging.getLogger(__name__)
RELEASES_API = "https://api.github.com/repos/2025je/eduescale/releases"
RELEASES_PAGE = "https://github.com/2025je/eduescale/releases/tag/"
PAGE_SIZE = 100
MAX_PAGES = 20
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
DESKTOP_TAG = re.compile(r"desktop-v([0-9]+\.[0-9]+\.[0-9]+)")


@dataclass(frozen=True)
class DesktopRelease:
    version: Version
    tag: str
    notes: str

    @property
    def url(self) -> str:
        return RELEASES_PAGE + self.tag


def desktop_releases(payload: Any) -> list[DesktopRelease]:
    if not isinstance(payload, list):
        raise TypeError("La respuesta de GitHub no contiene una lista de versiones.")

    releases = []
    for item in payload:
        if not isinstance(item, dict):
            raise TypeError("GitHub devolvió una versión con formato inválido.")
        tag = item.get("tag_name")
        if not isinstance(tag, str):
            raise TypeError("GitHub devolvió una versión sin etiqueta válida.")
        match = DESKTOP_TAG.fullmatch(tag)
        if not match or item.get("draft") is True or item.get("prerelease") is True:
            continue
        assets = item.get("assets")
        if not isinstance(assets, list):
            raise TypeError("GitHub devolvió una lista de archivos inválida.")
        installer = f"EduEscale-Setup-{match.group(1)}.exe"
        if not any(
            isinstance(asset, dict)
            and asset.get("name") == installer
            and asset.get("state") == "uploaded"
            for asset in assets
        ):
            continue
        notes = item.get("body")
        if notes is not None and not isinstance(notes, str):
            raise ValueError("GitHub devolvió notas de versión inválidas.")
        releases.append(DesktopRelease(Version(match.group(1)), tag, notes or ""))
    return releases


class UpdateViewModel(QObject):
    stateChanged = Signal()

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        network: QNetworkAccessManager | None = None,
        current_version: str | None = None,
        offline: bool = False,
    ) -> None:
        super().__init__(parent)
        self._network = network or QNetworkAccessManager(self)
        self._offline = offline
        self._current_version = Version(
            current_version
            if current_version is not None
            else eduescale_application_version()
        )
        self._busy = False
        self._status = ""
        self._release: DesktopRelease | None = None
        self._latest: DesktopRelease | None = None
        self._page = 0
        self._task_timer: TaskTimer | None = None

    @Property(bool, notify=stateChanged)
    def busy(self) -> bool:
        return self._busy

    @Property(str, notify=stateChanged)
    def status(self) -> str:
        return self._status

    @Property(bool, notify=stateChanged)
    def available(self) -> bool:
        return self._release is not None

    @Property(str, notify=stateChanged)
    def notes(self) -> str:
        if self._release is None:
            return ""
        notes = self._release.notes
        return notes[:6000] + ("\n…" if len(notes) > 6000 else "")

    @Slot()
    def check(self) -> None:
        if self._busy:
            return
        if self._offline:
            self._status = "Las actualizaciones no están disponibles en modo offline."
            self.stateChanged.emit()
            return
        self._task_timer = TaskTimer("Buscar actualizaciones")
        self._busy = True
        self._status = "Consultando GitHub…"
        self._release = None
        self._latest = None
        self._page = 0
        self.stateChanged.emit()
        try:
            self._request_page()
        except Exception:
            self._task_timer.finish("Fallida")
            self._task_timer = None
            self._busy = False
            self.stateChanged.emit()
            raise

    def _request_page(self) -> None:
        self._page += 1
        request = QNetworkRequest(
            QUrl(f"{RELEASES_API}?per_page={PAGE_SIZE}&page={self._page}")
        )
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"User-Agent", b"EduEscale-Desktop")
        request.setTransferTimeout(15000)
        reply = self._network.get(request)
        reply.finished.connect(lambda: self._page_finished(reply))

    def _page_finished(self, reply: QNetworkReply) -> None:
        try:
            if reply.error() != QNetworkReply.NetworkError.NoError:
                raise ValueError(f"No se pudo consultar GitHub: {reply.errorString()}")
            data = bytes(reply.readAll().data())
            if len(data) > MAX_RESPONSE_BYTES:
                raise ValueError("La respuesta de GitHub es demasiado grande.")
            payload = json.loads(data)
            releases = desktop_releases(payload)
            for release in releases:
                if self._latest is None or release.version > self._latest.version:
                    self._latest = release
            if len(payload) == PAGE_SIZE:
                if self._page >= MAX_PAGES:
                    raise ValueError(
                        "Hay demasiadas versiones para completar la consulta."
                    )
                self._request_page()
                return
            if self._latest is None:
                self._status = "No hay versiones de Desktop publicadas en GitHub."
            elif self._latest.version > self._current_version:
                self._release = self._latest
                self._status = f"Disponible: versión {self._latest.version}."
            else:
                self._status = "Ya tienes la última versión publicada de Desktop."
        except (TypeError, ValueError, UnicodeDecodeError) as error:
            if self._task_timer is not None:
                self._task_timer.finish("Fallida")
                self._task_timer = None
            LOGGER.warning("Could not check desktop updates: %s", error)
            self._status = str(error)
        else:
            if self._task_timer is not None:
                self._task_timer.finish("Completada")
                self._task_timer = None
        finally:
            reply.deleteLater()
        self._busy = False
        self.stateChanged.emit()

    def shutdown(self) -> None:
        if self._task_timer is not None:
            self._task_timer.finish("Cancelada")
            self._task_timer = None

    @Slot()
    def openRelease(self) -> None:
        if self._release is None:
            self._status = "Busca una actualización antes de abrir la descarga."
        elif not QDesktopServices.openUrl(QUrl(self._release.url)):
            LOGGER.error("Could not open desktop release page: %s", self._release.url)
            self._status = "No se pudo abrir la página de descarga en el navegador."
        else:
            return
        self.stateChanged.emit()
