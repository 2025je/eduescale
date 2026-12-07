import logging
import math
from pathlib import Path

from PySide6.QtCore import QObject, Signal, Slot

from eduescale.gui.contracts.ports import DataSource, OfflineMapRunnerPort

LOGGER = logging.getLogger(__name__)


class OfflineMapViewModel(QObject):
    locationsReceived = Signal(list)
    locationsCleared = Signal()
    locationsRemoved = Signal(list)
    detailsChanged = Signal(list)
    limitChanged = Signal(bool)
    errorRaised = Signal(str, str)

    def __init__(self, runner: OfflineMapRunnerPort, parent: QObject | None = None):
        super().__init__(parent)
        self._runner = runner
        self._initialized = False
        self._enabled = False
        self._details: dict[str, dict[str, object]] = {}
        runner.viewportReceived.connect(self._receive_viewport)
        runner.failed.connect(self._failed)

    def details(self, school_id: str) -> dict[str, object]:
        details = self._details.get(school_id)
        if details is None:
            LOGGER.warning(
                "Requested details for unknown offline school %s.", school_id
            )
            return {}
        return details.copy()

    def set_visible(
        self, enabled: bool, data_source: DataSource, database_path: Path | None
    ) -> None:
        if self._initialized and self._enabled == enabled:
            return
        self._initialized = True
        self._enabled = enabled
        self.refresh(data_source, database_path)

    def refresh(self, data_source: DataSource, database_path: Path | None) -> None:
        if not self._initialized:
            return
        self._runner.cancel()
        self._details.clear()
        self.locationsCleared.emit()
        self.limitChanged.emit(False)
        if (
            data_source == "offline"
            and self._enabled
            and database_path is not None
            and database_path.is_file()
        ):
            self._runner.start(database_path)

    def set_viewport(
        self, west: float, south: float, east: float, north: float
    ) -> None:
        bounds = (west, south, east, north)
        if (
            not all(math.isfinite(value) for value in bounds)
            or east < west
            or south > north
        ):
            LOGGER.error("Invalid offline map viewport: %s", bounds)
            self.errorRaised.emit(
                "No se pudieron mostrar colegios de la base offline",
                "La extensión del mapa no es válida.",
            )
            return
        self._runner.set_viewport(bounds)

    @Slot(str)
    def _failed(self, details: str) -> None:
        self._details.clear()
        self.locationsCleared.emit()
        self.limitChanged.emit(False)
        self.errorRaised.emit(
            "No se pudieron mostrar colegios de la base offline", details
        )

    @Slot(list, bool)
    def _receive_viewport(
        self, details: list[dict[str, object]], exceeded: bool
    ) -> None:
        next_details = {str(item["schoolId"]): item for item in details}
        removed = list(self._details.keys() - next_details.keys())
        changed = [
            item
            for school_id, item in next_details.items()
            if self._details.get(school_id) != item
        ]
        self._details = next_details
        if removed:
            self.locationsRemoved.emit(removed)
        if changed:
            self.detailsChanged.emit([str(item["schoolId"]) for item in changed])
            self.locationsReceived.emit(
                [
                    {
                        "schoolId": item["schoolId"],
                        "nombre": item["nombre"],
                        "longitud": item["longitud"],
                        "latitud": item["latitud"],
                        "gestionTipo": item["gestionTipo"],
                        "nivelGlifos": item["nivelGlifos"],
                    }
                    for item in changed
                ]
            )
        self.limitChanged.emit(exceeded)
