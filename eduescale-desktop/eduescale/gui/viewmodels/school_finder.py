import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from eduescale_contracts.eduescale import EDUESCALE_FORMAT_VERSION
from eduescale_contracts.eduescale.origin import BaseDistrict
from PySide6.QtCore import (
    Property,
    QObject,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QGuiApplication

from eduescale.application.errors import DataAccessError
from eduescale.application.export_policy import (
    android_data_path,
    eduescale_application_version,
)
from eduescale.application.exports.options import ExportOptions
from eduescale.application.models import OfflineDatabaseLocationSummary
from eduescale.gui.adapters.about import load_about_info
from eduescale.gui.adapters.basemap import BasemapManager
from eduescale.gui.adapters.layer_manager import (
    LayerManagerController,
    schools_limit_message,
)
from eduescale.gui.adapters.layer_styles import LayerStylesController
from eduescale.gui.adapters.local_database import InitialDatabaseMetadataWorker
from eduescale.gui.adapters.road_tiles import RoadTileProvider
from eduescale.gui.adapters.school_qr import school_navigation_qr_codes
from eduescale.gui.adapters.travel_time import TravelTimes
from eduescale.gui.contracts.ports import (
    MAX_VISIBLE_SCHOOL_LIMIT,
    MIN_VISIBLE_SCHOOL_LIMIT,
    DataSource,
    DistrictMapCatalogPort,
    ExportRunnerPort,
    LocationServicePort,
    OfflineDatabaseUseCasesPort,
    OfflineMapRunnerPort,
)
from eduescale.gui.services.database_reminder import DatabaseReminder
from eduescale.gui.services.export_history import ExportHistoryStorePort
from eduescale.gui.services.export_request_service import ExportRequestServicePort
from eduescale.gui.services.map_fuzzy_search import MapFuzzySearch
from eduescale.gui.services.offline_database_update import (
    OfflineDatabaseUpdateServicePort,
)
from eduescale.gui.services.preferences import DesktopPreferencesPort
from eduescale.gui.services.saved_search_service import (
    PortableSavedSearchServicePort,
    SavedSearchError,
)
from eduescale.gui.services.school_search_service import SchoolSearchRequestServicePort
from eduescale.gui.services.school_search_workflow import SchoolSearchWorkflowPort
from eduescale.gui.viewmodels.analytics import AnalyticsViewModel
from eduescale.gui.viewmodels.appearance import AppearanceViewModel
from eduescale.gui.viewmodels.exports import ExportViewModel
from eduescale.gui.viewmodels.locations import LocationSelectionViewModel
from eduescale.gui.viewmodels.log_viewer import LogViewerViewModel
from eduescale.gui.viewmodels.offline_map import OfflineMapViewModel
from eduescale.gui.viewmodels.search_operations import SearchOperationsViewModel
from eduescale.gui.viewmodels.task_timings import TaskTimingsViewModel
from eduescale.gui.viewmodels.travel_district_suggestion_model import (
    TravelDistrictSuggestionModel,
)
from eduescale.gui.viewmodels.updates import UpdateViewModel
from eduescale.infrastructure.navigation import google_maps_url, waze_url
from eduescale.infrastructure.runtime.logging_config import LOG_FILE_NAME

LOGGER = logging.getLogger(__name__)


class SchoolFinderViewModel(QObject):
    regionsChanged = Signal()
    provincesChanged = Signal()
    districtsChanged = Signal()
    darkThemeChanged = Signal()
    themeModeChanged = Signal()
    highContrastChanged = Signal()
    savedSearchesLoaded = Signal(list)
    exportHistoryChanged = Signal()
    schoolLocationsReceived = Signal(list)
    offlineMapLocationsReceived = Signal(list)
    offlineMapLocationsCleared = Signal()
    offlineMapLocationsRemoved = Signal(list)
    offlineMapDetailsChanged = Signal(list)
    offlineMapLimitChanged = Signal(bool)
    visibleSchoolLimitChanged = Signal()
    schoolSearchStarted = Signal()
    schoolSearchCompleted = Signal()
    schoolSearchStopped = Signal(str)
    stateChanged = Signal()
    errorRaised = Signal(str, str)

    def __init__(
        self,
        location_service: LocationServicePort,
        school_search_workflow: SchoolSearchWorkflowPort,
        parent: QObject | None = None,
        export_runner: ExportRunnerPort | None = None,
        *,
        offline_database_use_cases: OfflineDatabaseUseCasesPort,
        offline_map_runner: OfflineMapRunnerPort,
        offline_database_update_service: OfflineDatabaseUpdateServicePort,
        export_history_store: ExportHistoryStorePort,
        district_map_catalog: DistrictMapCatalogPort,
        preferences: DesktopPreferencesPort,
        saved_search_service: PortableSavedSearchServicePort,
        school_search_service: SchoolSearchRequestServicePort,
        export_request_service: ExportRequestServicePort,
        data_directory: Path,
        travel_times: TravelTimes,
        basemap: BasemapManager | None = None,
        offline_mode: bool = False,
        initial_theme: str | None = None,
        log_path: Path | None = None,
    ):
        super().__init__(parent)
        self._shutdown = False
        self._map_fuzzy_search = MapFuzzySearch(self)
        self._database_reminder = DatabaseReminder(self)
        self._database_reminder.changed.connect(self.stateChanged.emit)
        self._basemap = basemap or BasemapManager(data_directory, parent=self)
        if export_runner is None:
            raise ValueError("El runner de exportación es obligatorio.")
        self._offline_database_use_cases = offline_database_use_cases
        self._offline_map_runner = offline_map_runner
        self._visible_school_limit = preferences.visible_school_limit()
        offline_map_runner.set_limit(self._visible_school_limit)
        self._offline_map = OfflineMapViewModel(offline_map_runner, self)
        self._offline_map.locationsReceived.connect(
            self.offlineMapLocationsReceived.emit
        )
        self._offline_map.locationsCleared.connect(self.offlineMapLocationsCleared.emit)
        self._offline_map.locationsRemoved.connect(self.offlineMapLocationsRemoved.emit)
        self._offline_map.detailsChanged.connect(self.offlineMapDetailsChanged.emit)
        self._offline_map.limitChanged.connect(self.offlineMapLimitChanged.emit)
        self._offline_map.errorRaised.connect(self.errorRaised.emit)
        self._travel_times = travel_times
        self._travel_district_suggestion_model = TravelDistrictSuggestionModel(self)
        self._district_map_catalog = district_map_catalog
        self._data_directory = data_directory
        self._analytics = AnalyticsViewModel(data_directory, self)
        log_directory = data_directory / "logs" if log_path is None else log_path.parent
        log_name = LOG_FILE_NAME if log_path is None else log_path.name
        self._log_viewer = LogViewerViewModel(log_directory, self, file_name=log_name)
        self._task_timings = TaskTimingsViewModel(
            log_directory, self, file_name=log_name
        )
        self._offline_mode = offline_mode
        self._updates = UpdateViewModel(self, offline=offline_mode)
        self._preferences = preferences
        self._layer_styles = LayerStylesController(preferences, self)
        self._layer_manager = LayerManagerController(preferences, self)
        self._road_tiles = RoadTileProvider(travel_times.graph.path, self)
        self._basemap.set_road_tiles(self._road_tiles)
        self._layer_manager.track_road_network(travel_times.graph)
        self._saved_search_service = saved_search_service
        self._appearance = AppearanceViewModel(
            preferences, self, initial_theme=initial_theme
        )
        self._appearance.themeModeChanged.connect(self.themeModeChanged.emit)
        self._appearance.darkThemeChanged.connect(self.darkThemeChanged.emit)
        self._appearance.highContrastChanged.connect(self.highContrastChanged.emit)
        self._appearance.errorRaised.connect(self.errorRaised.emit)
        self._data_source: DataSource = (
            "offline" if offline_mode else preferences.data_source()
        )
        self._offline_database_path = preferences.offline_database_path()
        self._offline_database_stats = self._database_stats_text(
            self._offline_database_path
        )
        self._initial_database_metadata_worker: InitialDatabaseMetadataWorker | None = (
            None
        )
        self._initial_database_metadata_pending = True
        self._offline_database_location_summary = OfflineDatabaseLocationSummary()
        if (
            self._offline_database_path is not None
            and self._offline_database_path.is_file()
        ):
            self._offline_database_stats = "Leyendo estadísticas de la base local..."
            QTimer.singleShot(0, self._start_initial_database_metadata)
        self._locations = LocationSelectionViewModel(
            location_service, district_map_catalog, self._data_source, self
        )
        self._locations.regionsChanged.connect(self.regionsChanged.emit)
        self._locations.provincesChanged.connect(self.provincesChanged.emit)
        self._locations.districtsChanged.connect(self.districtsChanged.emit)
        self._locations.stateChanged.connect(self.stateChanged.emit)
        self._locations.statusChanged.connect(self._location_status_changed)
        self._district_codes = district_map_catalog.district_codes
        self._map_department_metadata = district_map_catalog.map_department_metadata
        self._map_province_metadata = district_map_catalog.map_province_metadata
        self._exports = ExportViewModel(
            export_runner,
            export_request_service,
            export_history_store,
            preferences,
            self,
            operation_running=lambda: self._operations.running,
        )
        self._exports.historyChanged.connect(self.exportHistoryChanged.emit)
        self._exports.errorRaised.connect(self.errorRaised.emit)
        self._operations = SearchOperationsViewModel(
            school_search_workflow,
            school_search_service,
            offline_database_update_service,
            offline_map_runner,
            self._exports,
            self,
        )
        self._operations.stateChanged.connect(self.stateChanged.emit)
        self._operations.errorRaised.connect(self.errorRaised.emit)
        self._operations.schoolLocationsReceived.connect(
            self.schoolLocationsReceived.emit
        )
        self._operations.schoolSearchStarted.connect(self.schoolSearchStarted.emit)
        self._operations.schoolSearchCompleted.connect(self.schoolSearchCompleted.emit)
        self._operations.schoolSearchStopped.connect(self.schoolSearchStopped.emit)
        self._operations.databasePublished.connect(self._database_published)
        self._operations.databasePublishFailed.connect(self._refresh_offline_map)
        self._exports.started.connect(self._operations.export_started)
        self._exports.finished.connect(self._operations.export_finished)
        self._location_service = location_service
        self._school_search_workflow = school_search_workflow
        self._export_runner = export_runner
        for dependency in (
            location_service,
            school_search_workflow,
            self._export_runner,
            self._offline_map_runner,
            self._travel_times,
        ):
            if isinstance(dependency, QObject) and dependency.parent() is None:
                dependency.setParent(self)
        LOGGER.info("Loaded local district boundary data.")
        self._locations.reload(self._data_source)

    def _start_initial_database_metadata(self) -> None:
        path = self._offline_database_path
        if not self._initial_database_metadata_pending or path is None:
            return
        worker = InitialDatabaseMetadataWorker(self._offline_database_use_cases, path)
        worker.completed.connect(self._initial_database_metadata_loaded)
        worker.failed.connect(self._initial_database_metadata_failed)
        worker.finished.connect(self._initial_database_metadata_finished)
        self._initial_database_metadata_worker = worker
        worker.start()

    @Slot(object, object)
    def _initial_database_metadata_loaded(
        self, path: Path, metadata: dict[str, str]
    ) -> None:
        if (
            not self._initial_database_metadata_pending
            or path != self._offline_database_path
        ):
            return
        self._initial_database_metadata_pending = False
        self._offline_database_stats = self._database_stats_text(path, metadata)
        self._database_reminder.set_metadata(metadata)
        self._operations.initial_metadata_loaded(path, metadata)
        self.stateChanged.emit()

    @Slot(object, str)
    def _initial_database_metadata_failed(self, path: Path, error: str) -> None:
        if (
            self._initial_database_metadata_pending
            and path == self._offline_database_path
        ):
            self._initial_database_metadata_pending = False
            self._offline_database_stats = (
                "No se pudieron leer las estadísticas de la base local."
            )
            self.stateChanged.emit()

    @Slot()
    def _initial_database_metadata_finished(self) -> None:
        worker = self.sender()
        if worker is self._initial_database_metadata_worker:
            self._initial_database_metadata_worker = None
            worker.deleteLater()

    @Property(QObject, constant=True)
    def logViewer(self) -> QObject:
        return self._log_viewer

    @Property(QObject, constant=True)
    def analytics(self) -> QObject:
        return self._analytics

    @Slot(str)
    def startAnalysis(self, source: str) -> None:
        if self._operations.running:
            self._analytics.start(None, "Espera a que termine la operación en curso.")
        elif source == "offline":
            path = self._offline_database_path
            if path is None or not path.is_file():
                self._analytics.start(None, "Selecciona una base offline disponible.")
            else:
                self._analytics.start(path)
        elif source == "results":
            path = self._exports.dataset_path
            if not self._exports.available or path is None or not path.is_file():
                self._analytics.start(
                    None, "No hay resultados disponibles para analizar."
                )
            else:
                self._analytics.start(path)
        else:
            self._analytics.start(None, "La fuente de datos no es válida.")

    @Property(QObject, constant=True)
    def taskTimings(self) -> QObject:
        return self._task_timings

    @Property(QObject, constant=True)
    def updates(self) -> QObject:
        return self._updates

    @Property(QObject, constant=True)
    def schoolTable(self) -> QObject:
        return self._operations.school_table

    @Property(str, notify=stateChanged)
    def schoolDataQualitySummary(self) -> str:
        return self._operations.quality_summary

    @Property(QObject, constant=True)
    def layerStyles(self) -> QObject:
        return self._layer_styles

    @Property(QObject, constant=True)
    def layerManager(self) -> QObject:
        return self._layer_manager

    @Property(int, notify=visibleSchoolLimitChanged)
    def visibleSchoolLimit(self) -> int:
        return self._visible_school_limit

    @Property(int, constant=True)
    def minVisibleSchoolLimit(self) -> int:
        return MIN_VISIBLE_SCHOOL_LIMIT

    @Property(int, constant=True)
    def maxVisibleSchoolLimit(self) -> int:
        return MAX_VISIBLE_SCHOOL_LIMIT

    @Property(str, notify=visibleSchoolLimitChanged)
    def schoolLimitMessage(self) -> str:
        return schools_limit_message(self._visible_school_limit)

    @Slot(int)
    def setVisibleSchoolLimit(self, limit: int) -> None:
        limit = max(MIN_VISIBLE_SCHOOL_LIMIT, min(MAX_VISIBLE_SCHOOL_LIMIT, limit))
        if limit == self._visible_school_limit:
            return
        self._visible_school_limit = limit
        self._offline_map_runner.set_limit(limit)
        self.visibleSchoolLimitChanged.emit()
        if not self._preferences.save_visible_school_limit(limit):
            LOGGER.error("No se pudo guardar el límite de colegios visibles.")
            self.errorRaised.emit(
                "No se pudo guardar el límite",
                "El límite se aplicó, pero no se pudo guardar para la próxima vez.",
            )

    @Property(QObject, constant=True)
    def travelTimes(self) -> QObject:
        return self._travel_times

    @Property(QObject, constant=True)
    def basemap(self) -> QObject:
        return self._basemap

    @Property(QObject, constant=True)
    def travelDistrictSuggestionModel(self) -> QObject:
        return self._travel_district_suggestion_model

    @Property(int, constant=True)
    def eduEscaleFormatVersion(self) -> int:
        return EDUESCALE_FORMAT_VERSION

    @Property(str, constant=True)
    def eduEscaleApplicationVersion(self) -> str:
        return eduescale_application_version()

    @Property("QVariantMap", constant=True)  # type: ignore[arg-type]
    def aboutInfo(self) -> dict[str, Any]:
        return load_about_info()

    @Property(list, notify=regionsChanged)
    def regions(self):
        return self._locations.regions

    @Property(list, notify=provincesChanged)
    def provinces(self):
        return self._locations.provinces

    @Property(list, notify=districtsChanged)
    def districts(self):
        return self._locations.districts

    @Property(list, notify=stateChanged)
    def districtCodes(self):
        return self._district_codes

    @Property(int, notify=stateChanged)
    def districtCount(self):
        return len(self._district_codes)

    @Property(dict, notify=stateChanged)
    def mapDepartmentMetadata(self):
        return self._map_department_metadata

    @Property(dict, notify=stateChanged)
    def mapProvinceMetadata(self):
        return self._map_province_metadata

    @Slot(list, list, list, result=list)
    def effectiveDistrictCodes(
        self,
        department_codes: list[str],
        province_codes: list[str],
        district_codes: list[str],
    ) -> list[str]:
        return self._district_map_catalog.effective_district_codes(
            department_codes,
            province_codes,
            district_codes,
        )

    @Slot(str, result="QVariant")
    def mapDistrictProperties(self, code: str) -> dict[str, str] | None:
        properties = self._district_map_catalog.district_properties(code)
        if properties is None:
            LOGGER.error("Requested metadata for unknown district code %s.", code)
        return properties

    @Slot(str, result="QVariant")
    def schoolDetails(self, school_id: str) -> dict[str, object]:
        return self._operations.school_details(school_id)

    @Slot("QVariantMap", result="QVariantMap")
    def schoolNavigationQrCodes(self, details: dict) -> dict[str, str]:
        return school_navigation_qr_codes(details)

    @Slot("QVariantMap", result="QVariantMap")
    def schoolNavigationLinks(self, details: dict) -> dict[str, str]:
        google = google_maps_url(details)
        waze = waze_url(details)
        if google is None or waze is None:
            return {}
        return {
            "googleMaps": google,
            "waze": waze,
            "coordinates": f"{details['latitud']}, {details['longitud']}",
        }

    @Slot(str)
    def copyToClipboard(self, text: str) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            LOGGER.error("The system clipboard is not available.")
            self.errorRaised.emit(
                "No se pudo copiar", "El portapapeles no está disponible."
            )
            return
        clipboard.setText(text)

    @Slot(str, result="QVariant")
    def offlineSchoolDetails(self, school_id: str) -> dict[str, object]:
        return self._offline_map.details(school_id)

    @Property(bool, notify=stateChanged)
    def regionsEnabled(self):
        return self._locations.regions_enabled

    @Property(bool, notify=stateChanged)
    def provincesEnabled(self):
        return self._locations.provinces_enabled

    @Property(bool, notify=stateChanged)
    def districtsEnabled(self):
        return self._locations.districts_enabled

    @Property(str, notify=themeModeChanged)
    def themeMode(self):
        return self._appearance.theme_mode

    @Property(bool, notify=darkThemeChanged)
    def darkTheme(self):
        return self._appearance.dark_theme

    @Property(bool, notify=highContrastChanged)
    def highContrast(self):
        return self._appearance.high_contrast

    @Property(list, notify=exportHistoryChanged)
    def exportHistory(self):
        return self._exports.history.entries

    @Property(str, notify=exportHistoryChanged)
    def exportHistoryWarning(self):
        return self._exports.history.warning

    @Slot(str)
    def setThemeMode(self, theme_mode: str):
        self._appearance.set_theme_mode(theme_mode)

    @Slot(bool)
    def setDarkTheme(self, dark_theme: bool):
        self.setThemeMode("dark" if dark_theme else "light")

    @Property(str, notify=stateChanged)
    def statusText(self):
        return self._operations.status_text

    @Property(bool, notify=stateChanged)
    def progressVisible(self):
        return self._operations.progress_visible

    @Property(int, notify=stateChanged)
    def progressValue(self):
        return self._operations.progress_value

    @Property(int, notify=stateChanged)
    def progressMaximum(self):
        return self._operations.progress_maximum

    @Property(bool, notify=stateChanged)
    def progressIndeterminate(self):
        return self._operations.progress_indeterminate

    @Property(str, notify=stateChanged)
    def progressMessage(self):
        return self._operations.progress_message

    @Property(bool, notify=stateChanged)
    def operationRunning(self):
        return self._operations.running

    @Property(bool, notify=stateChanged)
    def cancelRequested(self):
        return self._operations.cancel_requested

    @Property(bool, notify=stateChanged)
    def exportRunning(self):
        return self._exports.running

    @Property(bool, notify=stateChanged)
    def exportsAvailable(self):
        return self._exports.available

    @Property(str, notify=stateChanged)
    def dataSource(self):
        return self._data_source

    @Property(bool, constant=True)
    def offlineMode(self) -> bool:
        return self._offline_mode

    @Property(bool, notify=stateChanged)
    def offlineDatabaseReminderDue(self) -> bool:
        return (
            self._database_reminder.due
            and self._offline_database_path is not None
            and self._offline_database_path.is_file()
        )

    @Property(QObject, constant=True)
    def mapFuzzySearch(self) -> QObject:
        return self._map_fuzzy_search

    @Property(str, notify=stateChanged)
    def offlineDatabaseName(self):
        if self._offline_database_path is None:
            return "Ninguna base local seleccionada"
        if not self._offline_database_path.is_file():
            return f"No se encontró {self._offline_database_path.name}"
        return self._offline_database_path.name

    @Property(str, notify=stateChanged)
    def offlineDatabaseUrl(self):
        if self._offline_database_path is None:
            return ""
        return QUrl.fromLocalFile(str(self._offline_database_path)).toString()

    @Property(str, notify=stateChanged)
    def defaultOfflineDatabaseUrl(self):
        path = self._offline_database_path
        if path is None:
            path = self._data_directory / "escale.sqlite3"
        return QUrl.fromLocalFile(str(path)).toString()

    @Property(str, notify=stateChanged)
    def offlineDatabaseStats(self):
        return self._offline_database_stats

    @Property(dict, notify=stateChanged)
    def offlineDatabaseLocationSummary(self) -> dict[str, object]:
        return self._offline_database_location_summary.model_dump(mode="json")

    @Property(bool, notify=stateChanged)
    def offlineDatabaseAvailable(self):
        return (
            self._offline_database_path is not None
            and self._offline_database_path.is_file()
        )

    @Property(str, notify=stateChanged)
    def defaultOutputUrl(self):
        return QUrl.fromLocalFile(str(self._exports.default_output_path())).toString()

    @Property(str, notify=stateChanged)
    def defaultEduEscaleOutputUrl(self):
        return QUrl.fromLocalFile(
            str(android_data_path(self._exports.default_output_path()))
        ).toString()

    @Property(str, notify=stateChanged)
    def defaultPdfOutputUrl(self):
        return QUrl.fromLocalFile(
            str(self._exports.default_output_path().with_suffix(".pdf"))
        ).toString()

    @Property(int, notify=stateChanged)
    def windowWidth(self):
        return self._preferences.window_size()[0]

    @Property(int, notify=stateChanged)
    def windowHeight(self):
        return self._preferences.window_size()[1]

    @Slot(int, int)
    def saveWindowSize(self, width: int, height: int):
        if not self._preferences.save_window_size(width, height):
            LOGGER.error("No se pudo guardar el tamaño de la ventana.")

    @Slot(str, result=str)
    def loadUiState(self, section: str) -> str:
        return self._preferences.ui_state(section)

    @Slot(str, str)
    def saveUiState(self, section: str, state: str):
        if not self._preferences.save_ui_state(section, state):
            LOGGER.error("No se pudo guardar el estado de la interfaz: %s.", section)
            self.errorRaised.emit(
                "No se pudo guardar el estado",
                "No se pudieron guardar las preferencias de la interfaz.",
            )

    @Slot(str)
    def setDataSource(self, source: str):
        if self._offline_mode and source == "online":
            self.errorRaised.emit(
                "Modo offline", "ESCALE en línea no está disponible en modo offline."
            )
            return
        if source not in {"online", "offline"}:
            self.errorRaised.emit(
                "Fuente no válida",
                "Selecciona ESCALE en línea o una base local.",
            )
            return
        if self._operations.running or self._exports.running:
            self.errorRaised.emit(
                "Operación en curso",
                "Espera a que termine la operación actual antes de cambiar de fuente.",
            )
            return
        if source == self._data_source:
            return

        selected_source: DataSource = "offline" if source == "offline" else "online"
        self._data_source = selected_source
        if not self._preferences.save_data_source(selected_source):
            LOGGER.error("No se pudo guardar la fuente de datos.")
        if selected_source == "offline":
            self._initial_database_metadata_pending = False
            path = self._offline_database_path
            metadata = None
            stats_error = False
            if path is not None and path.is_file():
                try:
                    metadata = self._offline_database_use_cases.read_metadata(path)
                except (DataAccessError, OSError, TypeError, ValueError) as error:
                    LOGGER.error(
                        "Could not read offline database statistics for %s: %s",
                        path,
                        error,
                    )
                    self.errorRaised.emit(
                        "No se pudieron leer las estadísticas", str(error)
                    )
                    stats_error = True
            self._offline_database_stats = (
                "No se pudieron leer las estadísticas de la base local."
                if stats_error
                else self._database_stats_text(path, metadata)
            )
            self._database_reminder.set_metadata(metadata)
            self._operations.status_text = (
                "Selecciona una base local de EduEscale."
                if self._offline_database_path is None
                else f"Fuente local: {self.offlineDatabaseName}."
            )
        else:
            self._operations.status_text = "Fuente de datos: ESCALE en línea."
        self._locations.reload(self._data_source)
        self.stateChanged.emit()
        self._refresh_offline_map()

    @Slot(str, result=bool)
    def selectOfflineDatabase(self, database_url: str) -> bool:
        if self._operations.running or self._exports.running:
            self.errorRaised.emit(
                "Operación en curso",
                "Espera a que termine la operación actual antes de seleccionar una base.",
            )
            return False
        selected_url = QUrl(database_url)
        if not selected_url.isLocalFile():
            self.errorRaised.emit(
                "Ruta no válida",
                "Selecciona una base de datos SQLite local.",
            )
            return False
        database_path = Path(selected_url.toLocalFile())
        if database_path.suffix.lower() != ".sqlite3":
            self.errorRaised.emit(
                "Formato no válido",
                "Selecciona un archivo .sqlite3 de EduEscale.",
            )
            return False
        try:
            metadata, location_summary = self._offline_database_use_cases.inspect(
                database_path
            )
        except (DataAccessError, OSError, TypeError, ValueError) as error:
            LOGGER.error(
                "Refusing invalid offline database %s: %s", database_path, error
            )
            self.errorRaised.emit("Base de datos no válida", str(error))
            return False

        self._offline_database_path = database_path
        self._database_reminder.set_metadata(metadata)
        self._initial_database_metadata_pending = False
        self._offline_database_stats = self._database_stats_text(
            database_path,
            metadata,
        )
        self._offline_database_location_summary = location_summary
        self._data_source = "offline"
        if not self._preferences.save_offline_database_selection(database_path):
            LOGGER.error("No se pudo guardar la ruta de la base local.")
        self._operations.status_text = f"Base local seleccionada: {database_path.name}."
        self._locations.reload(self._data_source)
        self.stateChanged.emit()
        self._refresh_offline_map()
        return True

    @Slot(bool)
    def setOfflineMapVisible(self, enabled: bool) -> None:
        self._offline_map.set_visible(
            enabled, self._data_source, self._offline_database_path
        )

    @Slot(float, float, float, float)
    def setOfflineMapViewport(
        self, west: float, south: float, east: float, north: float
    ) -> None:
        self._offline_map.set_viewport(west, south, east, north)

    def _refresh_offline_map(self) -> None:
        self._offline_map.refresh(self._data_source, self._offline_database_path)

    @staticmethod
    def _database_stats_text(
        database_path: Path | None,
        metadata: dict[str, str] | None = None,
    ) -> str:
        if database_path is None or not database_path.is_file():
            return "Sin base local disponible."
        values = metadata or {}
        unique_records = values.get("unique_records")
        total_records = values.get("total_records")
        pages = values.get("pages")
        updated_at = values.get("updated_at")
        retries = values.get("pages_retried", "0")
        resumed_pages = values.get("resumed_pages", "0")
        duration_seconds = values.get("download_duration_seconds")
        if (
            unique_records is None
            or total_records is None
            or pages is None
            or updated_at is None
        ):
            return "Estadísticas pendientes de una actualización."
        try:
            unique_count = int(unique_records)
            total_count = int(total_records)
            page_count = int(pages)
            retry_count = int(retries)
            resumed_count = int(resumed_pages)
            updated = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
            formatted_date = updated.astimezone().strftime("%Y-%m-%d %H:%M")
            unique_label = "colegio único" if unique_count == 1 else "colegios únicos"
            pages_label = (
                "página verificada" if page_count == 1 else "páginas verificadas"
            )
            stats = (
                f"{unique_count:,} {unique_label} de {total_count:,} resultados · "
                f"{page_count:,} {pages_label}"
            )
            diagnostics = []
            if resumed_count:
                diagnostics.append(f"{resumed_count:,} páginas reanudadas")
            if retry_count:
                diagnostics.append(f"{retry_count:,} reintentos")
            if duration_seconds is not None:
                duration_minutes = int(duration_seconds) // 60
                diagnostics.append(f"{duration_minutes:,} min de descarga")
            if diagnostics:
                stats += " · " + " · ".join(diagnostics)
            return f"{stats} · actualizada {formatted_date}"
        except (ValueError, OverflowError) as error:
            LOGGER.error("La estadística de actualización no es válida: %s", error)
            return "La base local no contiene estadísticas válidas."

    @Slot(str)
    def selectRegion(self, region_code: str):
        self._locations.select_region(region_code)

    @Slot(str)
    def selectProvince(self, province_code: str):
        self._locations.select_province(province_code)

    @Slot(str)
    def _location_status_changed(self, status: str) -> None:
        self._operations.status_text = status

    @Slot(str, str, result=bool)
    @Slot(str, "QVariantList", result=bool)
    def saveSavedSearches(
        self,
        output_url: str,
        searches: list[dict[str, object]],
    ) -> bool:
        try:
            self._saved_search_service.save(output_url, searches)
        except SavedSearchError as error:
            self.errorRaised.emit(error.title, error.details)
            return False
        return True

    @Slot("QVariantMap", result=str)
    def savedSearchKey(self, search: dict[str, object]) -> str:
        return self._saved_search_service.filter_set_key(search)

    @Slot(str, result=bool)
    def loadSavedSearches(self, input_url: str) -> bool:
        try:
            searches = self._saved_search_service.load(input_url)
        except SavedSearchError as error:
            self.errorRaised.emit(error.title, error.details)
            return False
        self.savedSearchesLoaded.emit(searches)
        return True

    @Slot(str, "QVariantList")
    def startSearch(
        self,
        output_url: str,
        filter_sets: list[dict[str, object]],
    ):
        self._operations.start_search(
            output_url,
            filter_sets,
            self._data_source,
            self._offline_database_path,
            self._database_reminder.updated_at,
        )

    @Slot(str, result=bool)
    def updateOfflineDatabase(self, output_url: str) -> bool:
        if self._offline_mode:
            self.errorRaised.emit(
                "Modo offline", "La actualización de la base requiere conexión."
            )
            return False
        return self._operations.update_database(output_url)

    @Slot()
    def cancelOperation(self):
        self._operations.cancel()

    @Slot(object, object)
    def _database_published(self, target_path: Path, metadata: dict[str, str]) -> None:
        self._initial_database_metadata_pending = False
        self._offline_database_path = target_path
        self._database_reminder.set_metadata(metadata)
        self._refresh_offline_map()
        self._offline_database_stats = self._database_stats_text(
            target_path,
            metadata,
        )
        if not self._preferences.save_offline_database_path(target_path):
            LOGGER.error("Could not save offline database path.")

    @Slot(str)
    @Slot(str, bool)
    @Slot(str, bool, str, str)
    def exportExcelFile(
        self,
        output_url: str,
        include_google_maps: bool = False,
        origin_json: str = "",
        distance: str = "straight",
    ):
        options = self._export_options(origin_json, distance) if origin_json else None
        if origin_json and options is None:
            return
        self._exports.start(
            "excel",
            output_url,
            include_google_maps=include_google_maps,
            options=options,
        )

    @Slot(str)
    @Slot(str, str)
    @Slot(str, str, bool)
    @Slot(str, str, bool, str)
    def exportEduEscaleFile(
        self,
        output_url: str,
        password: str = "",
        compressed: bool = False,
        origin_json: str = "",
    ):
        options = self._export_options(origin_json, "straight") if origin_json else None
        if origin_json and options is None:
            return
        self._exports.start(
            "eduescale",
            output_url,
            password=password or None,
            compressed=compressed,
            options=options,
        )

    @Slot(str)
    @Slot(str, bool)
    @Slot(str, bool, str, str)
    def exportPdfFile(
        self,
        output_url: str,
        include_google_maps: bool = False,
        origin_json: str = "",
        distance: str = "straight",
    ):
        options = self._export_options(origin_json, distance) if origin_json else None
        if origin_json and options is None:
            return
        self._exports.start(
            "pdf", output_url, include_google_maps=include_google_maps, options=options
        )

    def _export_options(self, origin_json: str, distance: str) -> ExportOptions | None:
        try:
            payload = json.loads(origin_json)
            if not isinstance(payload, dict):
                raise TypeError("El distrito base no es válido.")
            transport = payload.pop("transporte", None)
            if transport not in ("auto", "pedestrian"):
                raise ValueError("El medio de transporte no es válido.")
            method: Literal["straight", "road"]
            if distance == "straight":
                method = "straight"
            elif distance == "road":
                method = "road"
            else:
                raise ValueError("El método de distancia no es válido.")
            origin = BaseDistrict.model_validate(payload)
            graph = self._travel_times.graph
            if distance == "road" and (not graph.supported or not graph.available):
                raise ValueError(
                    "Descarga la red vial antes de exportar por carretera."
                )
            return ExportOptions(
                origin, method, transport, graph.path if method == "road" else None
            )
        except (ValueError, TypeError) as error:
            self.errorRaised.emit("No se pudo preparar la exportación", str(error))
            return None

    @Slot()
    def shutdown(self):
        if self._shutdown:
            return
        self._shutdown = True
        self._analytics.shutdown()
        self._map_fuzzy_search.shutdown()
        self._database_reminder.shutdown()
        self._task_timings.shutdown()
        self._updates.shutdown()
        self._initial_database_metadata_pending = False
        worker = self._initial_database_metadata_worker
        if worker is not None:
            worker.wait()
            worker.deleteLater()
            self._initial_database_metadata_worker = None
        self._offline_map_runner.shutdown()
        self._travel_times.shutdown()
        self._road_tiles.shutdown()
        self._basemap.shutdown()
        self._export_runner.shutdown()
        self._school_search_workflow.shutdown()
        self._exports.shutdown()
        self._operations.shutdown()
        self._location_service.shutdown()
