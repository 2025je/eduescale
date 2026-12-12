import json
import logging
from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QSettings, QStandardPaths

from eduescale.gui.contracts.ports import (
    DEFAULT_VISIBLE_SCHOOL_LIMIT,
    MAX_VISIBLE_SCHOOL_LIMIT,
    MIN_VISIBLE_SCHOOL_LIMIT,
    DataSource,
)

LOGGER = logging.getLogger(__name__)

UI_STATE_FIELDS = {
    "window": {"x", "y", "maximized"},
    "search": {
        "searches",
        "tab",
        "districts",
        "region",
        "province",
        "district",
        "management",
        "levels",
    },
    "selectionMap": {
        "camera",
        "style",
        "visible",
        "clustering",
        "minutes",
        "straight",
        "road",
        "roadBands",
        "transport",
        "speed",
    },
    "resultsMap": {
        "camera",
        "style",
        "visible",
        "clustering",
        "minutes",
        "straight",
        "road",
        "roadBands",
        "transport",
        "speed",
    },
    "export": {"compressed", "protectedFile", "includeGoogleMaps"},
    "accessibility": {"textScale"},
    "layerStyles": {
        "schools",
        "districts",
        "selectedDistricts",
        "routes",
        "roads",
        "reach",
        "origin",
        "visits",
    },
    "schoolVisits": {"statuses"},
    "layerTree": {"schema", "sources", "tree", "active"},
    "savedViews": {"views"},
}

VISIT_STATUSES = {"visitado", "pendiente", "observaciones"}


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"invalid number {value}")


def _decode_ui_state(section: str, state: str) -> dict:
    if (
        section not in UI_STATE_FIELDS
        or not isinstance(state, str)
        or len(state) > 1_000_000
    ):
        raise ValueError("unknown section or invalid state size")
    data = json.loads(state, parse_constant=_reject_json_constant)
    if not isinstance(data, dict) or data.keys() - UI_STATE_FIELDS[section]:
        raise ValueError("unexpected state fields")
    if (
        section == "accessibility"
        and "textScale" in data
        and (
            isinstance(data["textScale"], bool)
            or data["textScale"] not in (1, 1.25, 1.5)
        )
    ):
        raise ValueError("invalid text scale")
    if section == "search":
        search_fields = {
            "name",
            "regionCode",
            "provinceCode",
            "districtCode",
            "regionLabel",
            "provinceLabel",
            "districtLabel",
            "management",
            "level",
        }
        if "searches" in data and (
            not isinstance(data["searches"], list)
            or any(
                not isinstance(item, dict)
                or set(item) != search_fields
                or any(
                    not isinstance(value, (str, type(None))) for value in item.values()
                )
                or not all(
                    isinstance(item.get(key), str)
                    for key in ("name", "management", "level")
                )
                for item in data["searches"]
            )
        ):
            raise ValueError("searches must contain valid search objects")
        if "districts" in data and (
            not isinstance(data["districts"], list)
            or any(not isinstance(code, str) for code in data["districts"])
        ):
            raise ValueError("districts must be a list of codes")
    if section in {"selectionMap", "resultsMap"} and data.get("camera") is not None:
        camera = data["camera"]
        if not isinstance(camera, dict) or set(camera) != {
            "longitude",
            "latitude",
            "zoom",
        }:
            raise ValueError("camera must contain longitude, latitude and zoom")
    if section == "layerStyles" and any(
        not isinstance(group, dict)
        or any(
            not isinstance(value, (str, int, float, bool))
            or (isinstance(value, str) and len(value) > 32)
            for value in group.values()
        )
        for group in data.values()
    ):
        raise ValueError("layer styles must contain simple values")
    if section == "layerTree" and (
        not isinstance(data.get("schema"), int)
        or not isinstance(data.get("sources", []), list)
        or not isinstance(data.get("tree", []), list)
    ):
        raise ValueError("layer tree must contain a schema, sources and tree")
    if section == "savedViews" and "views" in data:
        views = data["views"]
        if not isinstance(views, list) or any(
            not isinstance(view, dict)
            or not isinstance(view.get("name"), str)
            or not isinstance(view.get("tree"), list)
            or not isinstance(view.get("camera", {}), dict)
            for view in views
        ):
            raise ValueError("views must contain a name, camera and layer tree")
    if section == "schoolVisits" and "statuses" in data:
        statuses = data["statuses"]
        if not isinstance(statuses, dict) or any(
            not isinstance(school_id, str)
            or len(school_id) > 64
            or status not in VISIT_STATUSES
            for school_id, status in statuses.items()
        ):
            raise ValueError("statuses must map school ids to visit statuses")
    return data


class DesktopPreferencesPort(Protocol):
    def ui_state(self, section: str) -> str: ...

    def save_ui_state(self, section: str, state: str) -> bool: ...

    def theme_mode(self) -> str: ...

    def save_theme_mode(self, mode: str) -> bool: ...

    def data_source(self) -> DataSource: ...

    def save_data_source(self, source: DataSource) -> bool: ...

    def offline_database_path(self) -> Path | None: ...

    def save_offline_database_path(self, path: Path) -> bool: ...

    def save_offline_database_selection(self, path: Path) -> bool: ...

    def last_export_directory(self) -> Path: ...

    def save_last_export_directory(self, directory: Path) -> bool: ...

    def window_size(self) -> tuple[int, int]: ...

    def save_window_size(self, width: int, height: int) -> bool: ...

    def visible_school_limit(self) -> int: ...

    def save_visible_school_limit(self, limit: int) -> bool: ...


class QSettingsDesktopPreferences:
    def __init__(self, settings: QSettings):
        self._settings = settings

    def ui_state(self, section: str) -> str:
        value = self._settings.value(f"uiState/{section}")
        if value is None:
            return "{}"
        try:
            _decode_ui_state(section, value)
        except (ValueError, TypeError) as error:
            LOGGER.error("Ignoring invalid saved UI state for %s: %s", section, error)
            return "{}"
        return value

    def save_ui_state(self, section: str, state: str) -> bool:
        try:
            _decode_ui_state(section, state)
        except (ValueError, TypeError) as error:
            LOGGER.error("Refusing invalid UI state for %s: %s", section, error)
            return False
        self._settings.setValue(f"uiState/{section}", state)
        return self._sync()

    def theme_mode(self) -> str:
        theme_mode = self._settings.value("appearance/themeMode")
        if theme_mode is None:
            if self._settings.contains("appearance/darkTheme"):
                return (
                    "dark"
                    if self._settings.value(
                        "appearance/darkTheme",
                        False,
                        type=bool,
                    )
                    else "light"
                )
            return "system"
        if theme_mode in ("system", "light", "dark"):
            return theme_mode
        LOGGER.error("Ignoring invalid saved theme mode %r.", theme_mode)
        return "system"

    def save_theme_mode(self, mode: str) -> bool:
        self._settings.setValue("appearance/themeMode", mode)
        return self._sync()

    def data_source(self) -> DataSource:
        source = self._settings.value("data/source", "online")
        if source == "online":
            return "online"
        if source == "offline":
            return "offline"
        LOGGER.error("Ignoring invalid saved data source %r.", source)
        return "online"

    def save_data_source(self, source: DataSource) -> bool:
        self._settings.setValue("data/source", source)
        return self._sync()

    def offline_database_path(self) -> Path | None:
        value = self._settings.value("data/offlineDatabasePath")
        if value is None:
            return None
        if not isinstance(value, str) or not value:
            LOGGER.error("Ignoring invalid saved offline database path.")
            return None
        return Path(value)

    def save_offline_database_path(self, path: Path) -> bool:
        self._settings.setValue("data/offlineDatabasePath", str(path))
        return self._sync()

    def save_offline_database_selection(self, path: Path) -> bool:
        self._settings.setValue("data/source", "offline")
        self._settings.setValue("data/offlineDatabasePath", str(path))
        return self._sync()

    def last_export_directory(self) -> Path:
        documents = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        default_directory = Path(documents) if documents else Path.home()
        value = self._settings.value("export/lastDirectory", str(default_directory))
        if isinstance(value, str):
            directory = Path(value)
            if directory.is_dir():
                return directory
        return default_directory

    def save_last_export_directory(self, directory: Path) -> bool:
        self._settings.setValue("export/lastDirectory", str(directory))
        return self._sync()

    def window_size(self) -> tuple[int, int]:
        return (
            self._window_dimension("window/width", 1280, 560),
            self._window_dimension("window/height", 760, 600),
        )

    def save_window_size(self, width: int, height: int) -> bool:
        self._settings.setValue("window/width", max(width, 560))
        self._settings.setValue("window/height", max(height, 600))
        return self._sync()

    def visible_school_limit(self) -> int:
        value = self._settings.value("map/visibleSchoolLimit")
        if not isinstance(value, (str, int, float)):
            return DEFAULT_VISIBLE_SCHOOL_LIMIT
        try:
            limit = int(value)
        except (TypeError, ValueError):
            return DEFAULT_VISIBLE_SCHOOL_LIMIT
        if not MIN_VISIBLE_SCHOOL_LIMIT <= limit <= MAX_VISIBLE_SCHOOL_LIMIT:
            return DEFAULT_VISIBLE_SCHOOL_LIMIT
        return limit

    def save_visible_school_limit(self, limit: int) -> bool:
        self._settings.setValue("map/visibleSchoolLimit", limit)
        return self._sync()

    def _window_dimension(self, key: str, default: int, minimum: int) -> int:
        value = self._settings.value(key, default)
        if not isinstance(value, (str, int, float)):
            return default
        try:
            dimension = int(value)
        except (TypeError, ValueError):
            return default
        return max(dimension, minimum)

    def _sync(self) -> bool:
        self._settings.sync()
        return self._settings.status() == QSettings.Status.NoError
