import json
import os
import sys
import time
from enum import IntEnum
from pathlib import Path

from packaging.version import Version
from PySide6.QtCore import (
    Q_ARG,
    QCoreApplication,
    QMetaObject,
    QObject,
    QPointF,
    QSettings,
    QStandardPaths,
    Qt,
    QUrl,
    Signal,
)
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlEngine, QQmlExpression
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWebEngineQuick import QtWebEngineQuick

from eduescale.application.use_cases.offline_database import (
    OfflineDatabaseUseCases,
)
from eduescale.gui.adapters.basemap import BasemapManager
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


class WorkflowStep(IntEnum):
    BASE_DISTRICT = 0
    SUGGESTIONS = 1
    FILTERS = 2
    REVIEW = 3
    SEARCHING = 4
    RESULTS = 5


def contrast_ratio(first, second):
    def luminance(color):
        channels = (color.redF(), color.greenF(), color.blueF())
        linear = (
            value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
            for value in channels
        )
        return sum(
            weight * value for weight, value in zip((0.2126, 0.7152, 0.0722), linear)
        )

    brighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (brighter + 0.05) / (darker + 0.05)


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


class FakeDownloadRunner(QObject):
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
        options=None,
    ):
        request = (export_type, database_path, output_path)
        if password is not None or compressed:
            request += (password, compressed)
        if include_google_maps:
            request += (include_google_maps,)
        if options is not None:
            request += (options,)
        self.started_requests.append(request)

    def shutdown(self):
        pass


application = QGuiApplication.instance()
if application is None:
    QtWebEngineQuick.initialize()
    QQuickStyle.setStyle("Universal")
    application = QGuiApplication([])
assert QStandardPaths.isTestModeEnabled()
assert QCoreApplication.applicationName().startswith("test-")
assert configure_application_font(application), (
    "No Fluent-compatible UI font could be loaded"
)
assert configure_application_icon(application), "Application icon could not be loaded"
assert not application.windowIcon().isNull()
settings = QSettings(sys.argv[2], QSettings.Format.IniFormat)
settings.setValue("export/lastDirectory", str(Path(sys.argv[2]).parent))
download_runner = FakeDownloadRunner()
export_runner = FakeExportRunner()
offline_database_use_cases = OfflineDatabaseUseCases(SqliteOfflineDatabaseRepository())
district_map_catalog = DistrictMapCatalog()
local_database_search_runner = LocalDatabaseSearchRunner(offline_database_use_cases)
offline_mode = os.environ.get("EDUESCALE_QML_SCENARIO") == "offline_launch"
view_model = SchoolFinderViewModel(
    FakeLocationService(),
    school_search_workflow=SchoolSearchWorkflow(
        download_runner,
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
        download_runner,
    ),
    export_request_service=ExportRequestService(),
    offline_database_use_cases=offline_database_use_cases,
    offline_map_runner=OfflineMapRunner(offline_database_use_cases),
    data_directory=Path(sys.argv[2]).parent,
    travel_times=TravelTimes(Path(sys.argv[2]).parent, offline=offline_mode),
    basemap=BasemapManager(Path(sys.argv[2]).parent, offline=offline_mode),
    offline_mode=offline_mode,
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
qml_load_started = time.perf_counter()
engine.load(QUrl(sys.argv[1]))
qml_load_seconds = time.perf_counter() - qml_load_started
assert engine.rootObjects(), (
    "\n".join(warning.toString() for warning in qml_warnings) or "Main.qml did not load"
)
window = engine.rootObjects()[0]
if os.environ.get("EDUESCALE_QML_SCENARIO") != "startup":
    assert window.setProperty("workflowStep", WorkflowStep.FILTERS)


def child(name):
    item = window.findChild(QObject, name)
    assert item is not None, f"Missing QML object: {name}"
    return item


def instrument_map(webview):
    script = "\n".join(
        (Path(__file__).parent / "js" / name).read_text(encoding="utf-8")
        for name in (
            "qml_map_instrumentation.js",
            "qml_smoke_common.js",
            "qml_scenario_search.js",
            "qml_scenario_offline_map.js",
        )
    )
    expression = QQmlExpression(
        QQmlEngine.contextForObject(webview),
        webview,
        "userScripts.collection = [{name: 'map-test-instrumentation', sourceCode: "
        + json.dumps(script)
        + ", injectionPoint: 2, worldId: 0}]; reload()",
    )
    expression.evaluate()
    assert not expression.hasError(), expression.error().toString()


if os.environ.get("EDUESCALE_QML_SCENARIO") != "startup":
    assert QMetaObject.invokeMethod(child("districtMap"), "ensureWebView")
    instrument_map(child("districtMapWebView"))
assert QMetaObject.invokeMethod(child("liveSchoolsMap"), "ensureWebView")
instrument_map(child("liveSchoolsMapWebView"))
if os.environ.get("EDUESCALE_QML_SCENARIO") != "startup":
    # Legacy map component scenarios exercise it independently of the filter UI.
    for item, expression_text in (
        (child("districtMap"), "visible = true"),
        (child("selectedDistrictList"), "visible = false"),
    ):
        expression = QQmlExpression(
            QQmlEngine.contextForObject(item), item, expression_text
        )
        expression.evaluate()
        assert not expression.hasError(), expression.error().toString()


def open_travel_settings(map_item, key="reach"):
    assert QMetaObject.invokeMethod(
        map_item, "showTravelSettings", Q_ARG("QVariant", key)
    )


def basemap_selector(qtbot, map_item):
    open_travel_settings(map_item, "basemap")
    name = (
        "liveMapStyleSelector"
        if map_item.property("schoolMode")
        else "mapStyleSelector"
    )
    return wait_for_object(qtbot, map_item, name)


def school_cluster_checkbox(qtbot, map_item):
    open_travel_settings(map_item, "schools")
    name = (
        "liveSchoolClusterCheckBox"
        if map_item.property("schoolMode")
        else "selectionSchoolClusterCheckBox"
    )
    return wait_for_object(qtbot, map_item, name)


def wait_for_object(qtbot, root, name, timeout=5000):
    qtbot.waitUntil(lambda: root.findChild(QObject, name) is not None, timeout=timeout)
    return root.findChild(QObject, name)


def qml_value(item, name):
    value = item.property(name)
    return value.toVariant() if hasattr(value, "toVariant") else value


def disable_map_travel_suggestions(map_item):
    # A QML assignment removes the existing binding; QObject.setProperty does not.
    expression = QQmlExpression(
        QQmlEngine.contextForObject(map_item),
        map_item,
        "autoSuggestTravelDistricts = false",
    )
    expression.evaluate()
    assert not expression.hasError(), expression.error().toString()


def wait_for_web_check(qtbot, webview, map_item, script, timeout=15000):
    previous_district = map_item.property("travelOriginDistrict")
    marker = "__web_check_complete__"
    assert previous_district != marker
    assert not map_item.property("loadingError"), map_item.property("loadingError")
    assert QMetaObject.invokeMethod(
        webview,
        "runJavaScript",
        Q_ARG(
            str,
            f"window.mapTestScripts.runCheck(() => ({script}), {json.dumps(marker)})",
        ),
    )
    try:
        qtbot.waitUntil(
            lambda: (
                map_item.property("travelOriginDistrict") == marker
                or bool(map_item.property("loadingError"))
            ),
            timeout=timeout,
        )
        assert not map_item.property("loadingError"), map_item.property("loadingError")
        assert map_item.property("travelOriginDistrict") == marker
    finally:
        assert map_item.setProperty("travelOriginDistrict", previous_district)


def wait_for_web_condition(qtbot, webview, map_item, condition, message):
    wait_for_web_check(
        qtbot,
        webview,
        map_item,
        f"window.mapTestScripts.waitForCondition(() => ({condition}), "
        f"{json.dumps(message)})",
    )


def select_map_codes(qtbot, webview, map_item, codes):
    expected_codes = []
    for code in codes:
        expected_codes.append(code)
        assert QMetaObject.invokeMethod(
            webview,
            "runJavaScript",
            Q_ARG(str, "window.selectBoundary('" + code + "')"),
        )
        qtbot.waitUntil(
            lambda expected_codes=expected_codes: (
                qml_value(map_item, "selectedCodes") == expected_codes
            ),
            timeout=5000,
        )
        assert qml_value(map_item, "selectedCodes") == expected_codes, (
            qml_value(map_item, "selectedCodes"),
            expected_codes,
            map_item.property("loadingError"),
            [warning.toString() for warning in qml_warnings],
        )


def assert_map_maximizes(
    qtbot, map_item, webview, button_name, while_maximized=None, use_escape=False
):
    surface = map_item.property("mapSurfaceItem")
    button = child(button_name)
    original_size = (surface.width(), surface.height())
    selection = qml_value(map_item, "selectedCodes")
    assert not map_item.property("maximized")
    wait_for_web_check(
        qtbot,
        webview,
        map_item,
        "window.mapTestScripts.saveCamera()",
    )
    button.click()
    qtbot.waitUntil(
        lambda: (
            map_item.property("maximized")
            and abs(surface.width() - window.width()) <= 1
            and abs(surface.height() - window.height()) <= 1
        ),
        timeout=5000,
    )
    assert map_item.property("maximized")
    assert abs(surface.width() - window.width()) <= 1
    assert abs(surface.height() - window.height()) <= 1
    assert button.property("text") == "Restaurar mapa"
    original_window_size = (window.width(), window.height())
    window.resize(window.width() + 80, window.height() + 40)
    qtbot.waitUntil(
        lambda: (
            abs(surface.width() - window.width()) <= 1
            and abs(surface.height() - window.height()) <= 1
        ),
        timeout=5000,
    )
    assert abs(surface.width() - window.width()) <= 1
    assert abs(surface.height() - window.height()) <= 1
    window.resize(*original_window_size)
    qtbot.waitUntil(
        lambda: (
            abs(surface.width() - original_window_size[0]) <= 1
            and abs(surface.height() - original_window_size[1]) <= 1
        ),
        timeout=5000,
    )
    if while_maximized:
        while_maximized()
    wait_for_web_check(
        qtbot,
        webview,
        map_item,
        "window.mapTestScripts.waitForMapResize()",
    )
    if use_escape:
        qtbot.keyClick(window, Qt.Key_Escape)
    else:
        button_center = button.mapToItem(
            window.contentItem(), QPointF(button.width() / 2, button.height() / 2)
        ).toPoint()
        qtbot.mouseMove(window, button_center)
        qtbot.mousePress(window, Qt.LeftButton, Qt.NoModifier, button_center)
        assert button.property("pressed"), {
            "position": (button_center.x(), button_center.y()),
            "window": (window.width(), window.height()),
            "surface": (surface.width(), surface.height()),
            "maximized": map_item.property("maximized"),
            "enabled": button.property("enabled"),
            "visible": button.property("visible"),
            "suggestions_dialog_visible": child(
                "travelDistrictSuggestionsDialog"
            ).property("visible"),
        }
        with qtbot.waitSignal(button.clicked, timeout=5000):
            qtbot.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, button_center)
    qtbot.waitUntil(lambda: not map_item.property("maximized"), timeout=5000)
    qtbot.waitUntil(
        lambda: (
            abs(surface.width() - original_size[0]) <= 1
            and abs(surface.height() - original_size[1]) <= 1
        ),
        timeout=5000,
    )
    assert not map_item.property("maximized")
    assert abs(surface.width() - original_size[0]) <= 1
    assert abs(surface.height() - original_size[1]) <= 1
    assert button.property("text") == "Maximizar mapa"
    assert qml_value(map_item, "selectedCodes") == selection
    wait_for_web_check(
        qtbot,
        webview,
        map_item,
        "window.mapTestScripts.waitForRestoredCamera()",
    )


def set_origin_and_wait(qtbot, webview, map_item, controller, longitude, latitude):
    previous_request = controller._request_id
    assert QMetaObject.invokeMethod(
        webview,
        "runJavaScript",
        Q_ARG(
            str,
            "travelLayer.setOrigin(" + json.dumps([longitude, latitude]) + ");",
        ),
    )
    qtbot.waitUntil(
        lambda: (
            controller._request_id > previous_request
            and controller.hasArea
            and not controller.busy
            and abs(map_item.property("travelLongitude") - longitude) < 0.00001
            and abs(map_item.property("travelLatitude") - latitude) < 0.00001
        ),
        timeout=8000,
    )
    assert controller._request_id > previous_request
    assert controller.hasArea, controller.status
    wait_for_web_check(
        qtbot,
        webview,
        map_item,
        f"window.mapTestScripts.waitForOriginArea({json.dumps([longitude, latitude])})",
    )


def wait_for_map_count(qtbot, map_item, count):
    qtbot.waitUntil(
        lambda: map_item.property("renderedFeatureCount") == count,
        timeout=10000,
    )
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
live_map_style_selector = live_schools_map.property("mapStyleSelector")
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
district_webview = (
    child("districtMapWebView")
    if os.environ.get("EDUESCALE_QML_SCENARIO") != "startup"
    else None
)
map_profile = district_webview.property("profile") if district_webview else None
map_level_label = child("mapLevelLabel")
map_style_selector = district_map.property("mapStyleSelector")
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
download_button_label = child("scrapeButtonLabel")
history_button = child("exportHistoryButton")
history_dialog = child("exportHistoryDialog")
offline_database_summary_dialog = child("offlineDatabaseSummaryDialog")
add_filter_button_label = child("addFilterSetButtonLabel")

logs_button = child("openLogsButton")
theme_selector = child("themeModeSelector")
logs_dialog = child("logViewerDialog")


def wait_for_frame(qtbot):
    with qtbot.waitSignal(window.afterAnimating, timeout=5000):
        window.requestUpdate()


def assert_logs_accessible(qtbot, button):
    assert button.property("visible")
    button.click()
    qtbot.waitUntil(lambda: logs_dialog.property("visible"))
    child("closeLogsButton").click()
    qtbot.waitUntil(lambda: not logs_dialog.property("visible"))


def assert_about_accessible(qtbot):
    button = child("aboutButton")
    assert button.property("visible")
    button.click()
    dialog = child("aboutDialog")
    qtbot.waitUntil(lambda: dialog.property("visible"))
    assert "0.1.0" in child("aboutVersionLabel").property("text")
    assert "MIT" in child("aboutLicenseLabel").property("text")
    components = view_model.aboutInfo["components"]
    assert {"httpx", "Protego"} <= {component["name"] for component in components}
    assert {
        "Desktop · Python",
        "Downloader · Python",
        "Contracts · Python",
    } <= {component["category"] for component in components}
    assert child("aboutComponentList").property("count") == len(components)
    assert child("checkDesktopUpdatesButton").property("visible")
    assert not child("openDesktopUpdateButton").property("visible")
    updates = view_model._updates
    updates._release = DesktopRelease(Version("0.2.0"), "desktop-v0.2.0", "Cambios")
    updates._status = "Disponible: versión 0.2.0."
    updates.stateChanged.emit()
    qtbot.waitUntil(lambda: child("openDesktopUpdateButton").property("visible"))
    assert child("desktopUpdateNotes").property("visible")
    assert "0.2.0" in child("desktopUpdateStatus").property("text")
    updates._release = None
    updates._status = ""
    updates.stateChanged.emit()
    child("aboutGeographicButton").click()
    geographic = child("aboutGeographicText")
    qtbot.waitUntil(lambda: geographic.property("visible"))
    assert "INEI" in geographic.property("text")
    assert "Fecha de la fuente: Desconocida" in geographic.property("text")
    assert "aproximados" in geographic.property("text")
    assert "OpenStreetMap" in geographic.property("text")
    child("aboutLicenseButton").click()
    qtbot.waitUntil(
        lambda: (
            "Permission is hereby granted" in child("aboutLicenseText").property("text")
        )
    )
    child("closeAboutButton").click()
    qtbot.waitUntil(lambda: not dialog.property("visible"))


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
