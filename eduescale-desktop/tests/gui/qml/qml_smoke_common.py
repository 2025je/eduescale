import json
import sys
import time
from pathlib import Path

from packaging.version import Version
from PySide6.QtCore import (
    Q_ARG,
    QMetaObject,
    QObject,
    QPointF,
    QSettings,
    Qt,
    QUrl,
    Signal,
)
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlEngine, QQmlExpression
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest
from PySide6.QtWebEngineQuick import QtWebEngineQuick

from eduescale.application.use_cases.offline_database import (
    OfflineDatabaseUseCases,
)
from eduescale.gui.adapters.local_database import LocalDatabaseSearchRunner
from eduescale.gui.adapters.offline_map import OfflineMapRunner
from eduescale.gui.adapters.travel_time import TravelTimes
from eduescale.gui.application import (
    configure_application_font,
    configure_application_icon,
)
from eduescale.gui.services.district_map_catalog import DistrictMapCatalog
from eduescale.gui.services.export_history import QSettingsExportHistoryStore
from eduescale.gui.services.export_request_service import ExportRequestService
from eduescale.gui.services.offline_database_update import OfflineDatabaseUpdateService
from eduescale.gui.services.preferences import QSettingsDesktopPreferences
from eduescale.gui.services.saved_search_service import PortableSavedSearchService
from eduescale.gui.services.school_search_service import SchoolSearchRequestService
from eduescale.gui.services.school_search_workflow import SchoolSearchWorkflow
from eduescale.gui.viewmodels import SchoolFinderViewModel
from eduescale.gui.viewmodels.updates import DesktopRelease
from eduescale.infrastructure.persistence.local_database import (
    SqliteOfflineDatabaseRepository,
)


class FakeLocationService(QObject):
    loaded = Signal(str, str, object)
    failed = Signal(str, str, str)

    def load(self, kind, parent_code=""):
        locations = {
            ("regions", ""): [("15", "Lima"), ("13", "La Libertad")],
            ("provinces", "15"): [("1501", "Lima")],
            ("provinces", "13"): [("1301", "Trujillo")],
            ("districts", "1501"): [("150101", "Lima")],
            ("districts", "1301"): [("130112", "Huanchaco")],
        }
        self.loaded.emit(kind, parent_code, locations.get((kind, parent_code), []))

    def shutdown(self):
        pass


class FakeScrapeRunner(QObject):
    started = Signal()
    progressChanged = Signal(object)
    schoolsReceived = Signal(object)
    completed = Signal(str, int, int, int)
    failed = Signal(str, str)
    cancelled = Signal()
    warning = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.started_requests = []
        self.cancel_calls = 0

    def start(self, output_path, filter_sets, *, purpose):
        self.started_requests.append((output_path, filter_sets, purpose))
        self.started.emit()

    def cancel(self):
        self.cancel_calls += 1

    def complete_database_download(self):
        return None

    def shutdown(self):
        pass


class FakeExportRunner(QObject):
    started = Signal(str)
    completed = Signal(str, str)
    failed = Signal(str, str, str)

    def __init__(self):
        super().__init__()
        self.started_requests = []

    def start(
        self,
        export_type,
        database_path,
        output_path,
        password=None,
        compressed=False,
        include_google_maps=False,
    ):
        request = (export_type, database_path, output_path)
        if password is not None or compressed:
            request += (password, compressed)
        if include_google_maps:
            request += (include_google_maps,)
        self.started_requests.append(request)

    def shutdown(self):
        pass


QtWebEngineQuick.initialize()
QQuickStyle.setStyle("Universal")
application = QGuiApplication([])
assert configure_application_font(application), (
    "No Fluent-compatible UI font could be loaded"
)
assert configure_application_icon(application), "Application icon could not be loaded"
assert not application.windowIcon().isNull()
settings = QSettings(sys.argv[2], QSettings.Format.IniFormat)
settings.setValue("export/lastDirectory", str(Path(sys.argv[2]).parent))
scrape_runner = FakeScrapeRunner()
export_runner = FakeExportRunner()
offline_database_use_cases = OfflineDatabaseUseCases(SqliteOfflineDatabaseRepository())
district_map_catalog = DistrictMapCatalog()
local_database_search_runner = LocalDatabaseSearchRunner(offline_database_use_cases)
view_model = SchoolFinderViewModel(
    FakeLocationService(),
    school_search_workflow=SchoolSearchWorkflow(
        scrape_runner,
        local_database_search_runner,
    ),
    preferences=QSettingsDesktopPreferences(settings),
    export_runner=export_runner,
    export_history_store=QSettingsExportHistoryStore(settings),
    district_map_catalog=district_map_catalog,
    saved_search_service=PortableSavedSearchService(district_map_catalog),
    school_search_service=SchoolSearchRequestService(
        district_map_catalog,
        offline_database_use_cases,
    ),
    offline_database_update_service=OfflineDatabaseUpdateService(
        offline_database_use_cases,
        scrape_runner,
    ),
    export_request_service=ExportRequestService(),
    offline_database_use_cases=offline_database_use_cases,
    offline_map_runner=OfflineMapRunner(offline_database_use_cases),
    data_directory=Path(sys.argv[2]).parent,
    travel_times=TravelTimes(Path(sys.argv[2]).parent),
)
school_locations = []
view_model.schoolLocationsReceived.connect(school_locations.extend)
view_model_errors = []
view_model.errorRaised.connect(
    lambda title, details: view_model_errors.append((title, details))
)
engine = QQmlApplicationEngine()
engine.addImportPath("qrc:/eduescale/gui/qml")
qml_warnings = []
engine.warnings.connect(lambda warnings: qml_warnings.extend(warnings))
engine.setInitialProperties({"viewModel": view_model})
engine.load(QUrl(sys.argv[1]))
assert engine.rootObjects(), (
    "\n".join(warning.toString() for warning in qml_warnings) or "Main.qml did not load"
)
window = engine.rootObjects()[0]


def child(name):
    item = window.findChild(QObject, name)
    assert item is not None, f"Missing QML object: {name}"
    return item


def instrument_map(webview):
    script = """
        Object.defineProperty(window, "maplibregl", {
            configurable: true,
            set(library) {
                const Map = library.Map;
                library.Map = class extends Map {
                    constructor(...args) {
                        super(...args);
                        window.map = this;
                    }
                };
                Object.defineProperty(window, "maplibregl", {
                    value: library, configurable: true, writable: true
                });
            }
        });
        Object.defineProperty(window, "QWebChannel", {
            configurable: false,
            get() { return this.testChannel; },
            set(Channel) {
                this.testChannel = function(transport, callback) {
                    return new Channel(transport, channel => {
                        window.bridge = channel.objects.mapBridge;
                        callback(channel);
                    });
                };
            }
        });
        function captureFactory(name, target) {
            let factory;
            Object.defineProperty(window, name, {
                configurable: true,
                get() { return factory; },
                set(value) {
                    factory = (...args) => {
                        const result = value(...args);
                        window[target] = result;
                        return result;
                    };
                }
            });
        }
        captureFactory("createBoundaryController", "testBoundaries");
        captureFactory("createSchoolLayer", "schoolLayer");
        captureFactory("createTravelLayer", "travelLayer");
        Object.defineProperty(window, "currentFeatures", {
            get() { return window.testBoundaries.features; }
        });
        for (const name of ["featureCode", "polygons", "insidePolygon", "interiorPoint"])
            window[name] = (...args) => window.testBoundaries[name](...args);
    """
    expression = QQmlExpression(
        QQmlEngine.contextForObject(webview),
        webview,
        "userScripts.collection = [{name: 'map-test-instrumentation', sourceCode: "
        + json.dumps(script)
        + ", injectionPoint: 2, worldId: 0}]; reload()",
    )
    expression.evaluate()
    assert not expression.hasError(), expression.error().toString()


instrument_map(child("districtMapWebView"))
instrument_map(child("liveSchoolsMapWebView"))


def qml_value(item, name):
    value = item.property(name)
    return value.toVariant() if hasattr(value, "toVariant") else value


def select_map_codes(webview, map_item, codes):
    expected_codes = []
    for code in codes:
        expected_codes.append(code)
        assert QMetaObject.invokeMethod(
            webview,
            "runJavaScript",
            Q_ARG(str, "window.selectBoundary('" + code + "')"),
        )
        deadline = time.monotonic() + 5
        while (
            qml_value(map_item, "selectedCodes") != expected_codes
            and time.monotonic() < deadline
        ):
            application.processEvents()
            time.sleep(0.025)
        assert qml_value(map_item, "selectedCodes") == expected_codes, (
            qml_value(map_item, "selectedCodes"),
            expected_codes,
            map_item.property("loadingError"),
            [warning.toString() for warning in qml_warnings],
        )


def assert_map_maximizes(
    map_item, webview, button_name, while_maximized=None, use_escape=False
):
    surface = map_item.property("mapSurfaceItem")
    button = child(button_name)
    original_size = (surface.width(), surface.height())
    selection = qml_value(map_item, "selectedCodes")
    assert not map_item.property("maximized")
    assert QMetaObject.invokeMethod(
        webview,
        "runJavaScript",
        Q_ARG(
            str,
            "window.cameraBeforeMaximize = {zoom: map.getZoom(),"
            " center: map.getCenter().toArray()};",
        ),
    )
    button.click()
    QTest.qWait(350)
    assert map_item.property("maximized")
    assert abs(surface.width() - window.width()) <= 1
    assert abs(surface.height() - window.height()) <= 1
    assert button.property("text") == "Restaurar mapa"
    original_window_size = (window.width(), window.height())
    window.resize(window.width() + 80, window.height() + 40)
    QTest.qWait(250)
    assert abs(surface.width() - window.width()) <= 1
    assert abs(surface.height() - window.height()) <= 1
    window.resize(*original_window_size)
    QTest.qWait(250)
    if while_maximized:
        while_maximized()
    assert QMetaObject.invokeMethod(
        webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (map.getCanvas().clientWidth !== map.getContainer().clientWidth"
            " || map.getCanvas().clientHeight !== map.getContainer().clientHeight)"
            " bridge.reportMapError('El mapa ampliado no se redimensionó');",
        ),
    )
    QTest.qWait(250)
    assert not map_item.property("loadingError"), map_item.property("loadingError")
    if use_escape:
        QTest.keyClick(window, Qt.Key_Escape)
    else:
        button_center = button.mapToItem(
            window.contentItem(), QPointF(button.width() / 2, button.height() / 2)
        ).toPoint()
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, button_center)
    QTest.qWait(350)
    assert not map_item.property("maximized")
    assert abs(surface.width() - original_size[0]) <= 1
    assert abs(surface.height() - original_size[1]) <= 1
    assert button.property("text") == "Maximizar mapa"
    assert qml_value(map_item, "selectedCodes") == selection
    assert QMetaObject.invokeMethod(
        webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (!travelLayer.area || Math.abs(map.getZoom() - cameraBeforeMaximize.zoom) > 0.001"
            " || Math.abs(map.getCenter().lng - cameraBeforeMaximize.center[0]) > 0.001"
            " || Math.abs(map.getCenter().lat - cameraBeforeMaximize.center[1]) > 0.001)"
            " bridge.reportMapError('El mapa no conservó la vista o el área');",
        ),
    )
    QTest.qWait(250)
    assert not map_item.property("loadingError"), map_item.property("loadingError")


def set_origin_and_wait(webview, map_item, controller, longitude, latitude):
    previous_request = controller._request_id
    assert QMetaObject.invokeMethod(
        webview,
        "runJavaScript",
        Q_ARG(
            str,
            "travelLayer.setOrigin(" + json.dumps([longitude, latitude]) + ");",
        ),
    )
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        application.processEvents()
        if (
            controller._request_id > previous_request
            and controller.hasArea
            and not controller.busy
            and abs(map_item.property("travelLongitude") - longitude) < 0.00001
            and abs(map_item.property("travelLatitude") - latitude) < 0.00001
        ):
            break
        time.sleep(0.025)
    assert controller._request_id > previous_request
    assert controller.hasArea, controller.status
    QTest.qWait(250)
    assert QMetaObject.invokeMethod(
        webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (!travelLayer.area || !insidePolygon("
            + json.dumps([longitude, latitude])
            + ", travelLayer.area.geometry.coordinates))"
            " bridge.reportMapError('El área no sigue el marcador');",
        ),
    )
    QTest.qWait(250)
    assert not map_item.property("loadingError"), map_item.property("loadingError")


def wait_for_map_count(map_item, count):
    deadline = time.monotonic() + 10
    while (
        map_item.property("renderedFeatureCount") != count
        and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.025)
    assert map_item.property("renderedFeatureCount") == count, (
        map_item.property("loadingError"),
        map_item.property("renderedFeatureCount"),
        count,
    )


filter_grid = child("filterGrid")
search_workspace = child("searchWorkspace")
criteria_card = child("criteriaCard")
searches_card = child("searchesCard")
scroll_view = child("filterScrollView")
dashboard_shell = child("dashboardShell")
vertical_scrollbar = child("pageVerticalScrollBar")
search_list_view = child("searchListView")
search_list_scrollbar = child("searchListVerticalScrollBar")
action_bar = child("actionBar")
action_surface = child("actionSurface")
source_bar = child("sourceBar")
source_label = child("sourceLabel")
dashboard_header = child("dashboardHeader")
action_buttons = child("actionButtons")
progress_indicator = child("progressIndicator")
status_label = child("statusLabel")
help_text = child("searchHelpText")
filter_sets = child("filterSetsModel")
district_map = child("districtMap")
live_schools_map = child("liveSchoolsMap")
live_map_bridge = child("liveMapBridge")
live_map_style_selector = child("liveMapStyleSelector")
school_wizard_review_page = child("schoolWizardReviewPage")
school_wizard_page = child("schoolWizardPage")
school_wizard_status = child("schoolWizardStatusLabel")
school_wizard_progress = child("schoolWizardProgress")
school_wizard_point_count = child("schoolWizardPointCount")
school_wizard_cancel_button = child("schoolWizardCancelButton")
school_wizard_excel_button = child("schoolWizardExcelButton")
school_wizard_pdf_button = child("schoolWizardPdfButton")
school_wizard_eduescale_button = child("schoolWizardEduEscaleButton")
school_details_card = child("schoolDetailsCard")
selection_controls = child("selectionControls")
location_tabs = child("locationTabs")
map_location_tab = child("mapLocationTab")
combo_location_tab = child("comboLocationTab")
map_location_tab_label = child("mapLocationTabLabel")
combo_location_tab_label = child("comboLocationTabLabel")
map_location_tab_indicator = child("mapLocationTabIndicator")
combo_location_tab_indicator = child("comboLocationTabIndicator")
department_combo = child("departmentCombo")
province_combo = child("provinceCombo")
district_combo = child("districtCombo")
selected_district_count = child("selectedDistrictCountLabel")
district_webview = child("districtMapWebView")
map_profile = district_webview.property("profile")
map_level_label = child("mapLevelLabel")
map_style_selector = child("mapStyleSelector")
clear_criteria_selection_button = child("clearCriteriaSelectionButton")
clear_saved_searches_button = child("clearSavedSearchesButton")
show_all_saved_searches_button = child("showAllSavedSearchesButton")
empty_state = child("emptySearchState")
brand_title = child("brandTitle")
brand_logo = child("brandLogo")
dashboard_header = child("dashboardHeader")
excel_dialog = child("excelSaveDialog")
pdf_dialog = child("pdfSaveDialog")
eduescale_dialog = child("eduEscaleSaveDialog")
version_info = child("eduEscaleVersionInfo")
assert version_info.property("text") == (
    f"Versión del formato: {view_model.property('eduEscaleFormatVersion')}\n"
    f"Versión de EduEscale Desktop: "
    f"{view_model.property('eduEscaleApplicationVersion')}"
)
download_button = child("scrapeButton")
scrape_button_label = child("scrapeButtonLabel")
history_button = child("exportHistoryButton")
history_dialog = child("exportHistoryDialog")
offline_database_summary_dialog = child("offlineDatabaseSummaryDialog")
add_filter_button_label = child("addFilterSetButtonLabel")

logs_button = child("openLogsButton")
theme_selector = child("themeModeSelector")
logs_dialog = child("logViewerDialog")


def assert_logs_accessible(button):
    assert button.property("visible")
    button.click()
    application.processEvents()
    assert logs_dialog.property("visible")
    child("closeLogsButton").click()
    application.processEvents()
    assert not logs_dialog.property("visible")


def assert_about_accessible():
    button = child("aboutButton")
    assert button.property("visible")
    button.click()
    application.processEvents()
    dialog = child("aboutDialog")
    assert dialog.property("visible")
    assert "0.1.0" in child("aboutVersionLabel").property("text")
    assert "MIT" in child("aboutLicenseLabel").property("text")
    assert child("aboutComponentList").property("count") > 50
    assert child("checkDesktopUpdatesButton").property("visible")
    assert not child("openDesktopUpdateButton").property("visible")
    updates = view_model._updates
    updates._release = DesktopRelease(Version("0.2.0"), "desktop-v0.2.0", "Cambios")
    updates._status = "Disponible: versión 0.2.0."
    updates.stateChanged.emit()
    application.processEvents()
    assert child("openDesktopUpdateButton").property("visible")
    assert child("desktopUpdateNotes").property("visible")
    assert "0.2.0" in child("desktopUpdateStatus").property("text")
    updates._release = None
    updates._status = ""
    updates.stateChanged.emit()
    child("aboutLicenseButton").click()
    application.processEvents()
    assert "Permission is hereby granted" in child("aboutLicenseText").property("text")
    child("closeAboutButton").click()
    application.processEvents()
    assert not dialog.property("visible")


def assert_persistent_header(page):
    for item in (brand_logo, logs_button, history_button, theme_selector):
        assert item.property("visible"), item.objectName()
    header_bottom = dashboard_header.mapToItem(
        window.contentItem(),
        QPointF(0, dashboard_header.property("height")),
    ).y()
    page_top = page.mapToItem(window.contentItem(), QPointF(0, 0)).y()
    assert page_top >= header_bottom


school_record = {
    "nombre": "Colegio Ejemplo",
    "direccion": "Av. Principal",
    "localidad": "Localidad",
    "cp": "Localidad",
    "turno": "Mañana",
    "alumnos": 10,
    "secciones": 2,
    "longitud": -77.2,
    "latitud": -12.1,
    "distrito": "Distrito",
    "provincia": "Provincia",
    "region": "Departamento",
    "gestion": "publica",
    "nivel": "primaria",
    "codigo_local": "000123",
}
