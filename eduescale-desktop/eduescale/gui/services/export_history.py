import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Literal, Protocol, TypedDict

from PySide6.QtCore import QSettings

from eduescale.gui.services.export_formats import export_format_for_signal

LOGGER = logging.getLogger(__name__)
MAX_EXPORT_HISTORY_ENTRIES = 50

ExportHistoryReadError = Literal[
    "unexpected_value_type",
    "invalid_json",
    "not_a_list",
    "invalid_entry",
]


class ExportHistoryEntry(TypedDict):
    timestamp: str
    format: str
    file: str
    status: str
    filters: str


class ExportHistoryStorePort(Protocol):
    def load(
        self,
    ) -> tuple[list[ExportHistoryEntry], ExportHistoryReadError | None]: ...

    def save(self, entries: list[ExportHistoryEntry]) -> bool: ...


class ExportHistory:
    def __init__(self, store: ExportHistoryStorePort):
        self._store = store
        self.entries, error = store.load()
        self.warning = (
            {
                "unexpected_value_type": "No se pudo leer el historial guardado.",
                "invalid_json": "El historial guardado está dañado.",
                "not_a_list": "El historial guardado tiene un formato no válido.",
                "invalid_entry": "El historial guardado contiene una entrada no válida.",
            }[error]
            if error is not None
            else ""
        )

    def record(
        self, export_type: str, file_name: str, status: str, filters: str
    ) -> bool:
        export_format = export_format_for_signal(export_type)
        entry: ExportHistoryEntry = {
            "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
            "format": export_format.label if export_format else export_type,
            "file": Path(file_name).name,
            "status": status,
            "filters": filters,
        }
        self.entries = [entry, *self.entries][:MAX_EXPORT_HISTORY_ENTRIES]
        if not self._store.save(self.entries):
            LOGGER.error("Could not save export history.")
            self.warning = "No se pudo guardar el historial."
            return False
        return True


class QSettingsExportHistoryStore:
    def __init__(self, settings: QSettings):
        self._settings = settings

    def load(
        self,
    ) -> tuple[list[ExportHistoryEntry], ExportHistoryReadError | None]:
        value = self._settings.value("export/history", "[]")
        if not isinstance(value, str):
            LOGGER.error("Saved export history has an unexpected value type.")
            return [], "unexpected_value_type"
        try:
            history = json.loads(value)
        except json.JSONDecodeError as error:
            LOGGER.error("Saved export history is invalid JSON: %s", error)
            return [], "invalid_json"
        if not isinstance(history, list):
            LOGGER.error("Saved export history is not a list.")
            return [], "not_a_list"

        entries: list[ExportHistoryEntry] = []
        keys = {"timestamp", "format", "file", "status", "filters"}
        for entry in history[:MAX_EXPORT_HISTORY_ENTRIES]:
            if (
                not isinstance(entry, dict)
                or set(entry) != keys
                or any(not isinstance(entry[key], str) for key in keys)
            ):
                LOGGER.error("Ignoring malformed saved export history entry.")
                return [], "invalid_entry"
            entries.append(
                {
                    "timestamp": entry["timestamp"],
                    "format": entry["format"],
                    "file": entry["file"],
                    "status": entry["status"],
                    "filters": entry["filters"],
                }
            )
        return entries, None

    def save(self, entries: list[ExportHistoryEntry]) -> bool:
        self._settings.setValue(
            "export/history",
            json.dumps(entries, ensure_ascii=False),
        )
        self._settings.sync()
        return self._settings.status() == QSettings.Status.NoError
