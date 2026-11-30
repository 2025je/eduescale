import logging
from pathlib import Path

from PySide6.QtCore import QObject, Signal, Slot

from eduescale.gui.contracts.ports import DataSource, OfflineMapRunnerPort

LOGGER = logging.getLogger(__name__)


class OfflineMapViewModel(QObject):
    locationsReceived = Signal(list)
    locationsCleared = Signal()
    detailsChanged = Signal(list)
    errorRaised = Signal(str, str)

    def __init__(self, runner: OfflineMapRunnerPort, parent: QObject | None = None):
        super().__init__(parent)
        self._runner = runner
        self._initialized = False
        self._enabled = False
        self._details: dict[str, dict[str, object]] = {}
        runner.schoolsReceived.connect(self.locationsReceived.emit)
        runner.detailsReceived.connect(self._receive_details)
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
        if (
            data_source == "offline"
            and self._enabled
            and database_path is not None
            and database_path.is_file()
        ):
            self._runner.start(database_path)

    @Slot(str)
    def _failed(self, details: str) -> None:
        self._details.clear()
        self.locationsCleared.emit()
        self.errorRaised.emit(
            "No se pudieron mostrar colegios de la base offline", details
        )

    @Slot(list)
    def _receive_details(self, details_batch: list[dict[str, object]]) -> None:
        changed_ids = []
        for details in details_batch:
            school_id = str(details["schoolId"])
            self._details[school_id] = details
            changed_ids.append(school_id)
        if changed_ids:
            self.detailsChanged.emit(changed_ids)
