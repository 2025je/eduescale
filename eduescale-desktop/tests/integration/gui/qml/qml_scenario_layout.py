import json
import sys
import threading
from pathlib import Path

from PySide6.QtCore import (
    Q_ARG,
    QCoreApplication,
    QMetaObject,
    QObject,
    QPoint,
    QPointF,
    Qt,
)
from PySide6.QtGui import QColor, QImageReader, QPalette, QRawFont, QWheelEvent

from .qml_smoke_common import (
    action_bar,
    action_buttons,
    action_surface,
    add_filter_button_label,
    application,
    basemap_selector,
    brand_logo,
    brand_title,
    child,
    clear_criteria_selection_button,
    combo_location_tab,
    combo_location_tab_indicator,
    combo_location_tab_label,
    contrast_ratio,
    criteria_card,
    dashboard_header,
    dashboard_shell,
    department_combo,
    disable_map_travel_suggestions,
    district_combo,
    district_map,
    district_webview,
    download_button,
    download_button_label,
    eduescale_dialog,
    empty_state,
    excel_dialog,
    filter_grid,
    filter_sets,
    help_text,
    history_button,
    history_dialog,
    live_map_style_selector,
    location_tabs,
    logs_button,
    map_level_label,
    map_location_tab,
    map_location_tab_indicator,
    map_location_tab_label,
    map_profile,
    map_style_selector,
    offline_database_summary_dialog,
    pdf_dialog,
    progress_indicator,
    province_combo,
    qml_value,
    school_wizard_page,
    school_wizard_review_page,
    scroll_view,
    search_list_scrollbar,
    search_list_view,
    search_workspace,
    searches_card,
    select_map_codes,
    selected_district_count,
    selection_controls,
    source_bar,
    source_label,
    status_label,
    theme_selector,
    vertical_scrollbar,
    view_model,
    wait_for_frame,
    wait_for_map_count,
    wait_for_web_condition,
    window,
)


def run(qtbot):
    scale_selector = child("textScaleSelector")
    initial_size = window.property("bodyFontSize")
    assert QMetaObject.invokeMethod(scale_selector, "activated", Q_ARG(int, 2))
    assert window.property("textScale") == 1.5
    assert window.property("bodyFontSize") > initial_size
    assert json.loads(view_model.loadUiState("accessibility")) == {"textScale": 1.5}
    window.resize(560, 600)
    wait_for_frame(qtbot)
    scale_right = scale_selector.mapToItem(
        dashboard_header, QPointF(scale_selector.width(), 0)
    ).x()
    theme_left = theme_selector.mapToItem(dashboard_header, QPointF(0, 0)).x()
    theme_right = theme_selector.mapToItem(
        dashboard_header, QPointF(theme_selector.width(), 0)
    ).x()
    assert scale_right <= theme_left
    assert theme_right <= dashboard_header.width()
    assert not child("textScaleSelectorDisplayText").property("truncated")
    assert not child("themeModeSelectorDisplayText").property("truncated")
    child("openAnalyticsButton").click()
    compact_analytics = child("analyticsDialog")
    qtbot.waitUntil(lambda: compact_analytics.property("visible"))
    from eduescale.gui.services.dataset_analytics import AnalyticsSummary
    from eduescale.gui.viewmodels import analytics as analytics_module

    release_reading = threading.Event()
    release_aggregation = threading.Event()
    original_analyze = analytics_module.analyze_dataset
    original_database = view_model._offline_database_path
    progress_database = Path(sys.argv[2]).parent / "analytics-progress.sqlite"
    progress_database.touch()

    def controlled_analysis(path, cancelled, on_progress):
        on_progress(2500, 10000, False)
        assert release_reading.wait(10)
        on_progress(10000, 10000, True)
        assert release_aggregation.wait(10)
        return AnalyticsSummary(10000, [], [], [])

    analytics_module.analyze_dataset = controlled_analysis
    view_model._offline_database_path = progress_database
    try:
        child("startAnalysisButton").click()
        status = child("analyticsStatus")
        bar = child("analyticsProgress")
        qtbot.waitUntil(lambda: "2,500 de 10,000" in status.property("text"))
        assert bar.property("visible")
        assert not bar.property("indeterminate")
        assert bar.property("value") == 0.25
        assert child("cancelAnalysisButton").property("visible")
        wait_for_frame(qtbot)
        close_button = child("closeAnalyticsButton")
        content = compact_analytics.property("contentItem")
        assert (
            close_button.mapToItem(content, QPointF(0, close_button.height())).y()
            <= content.height()
        )
        release_reading.set()
        qtbot.waitUntil(lambda: "Calculando totales" in status.property("text"))
        assert bar.property("indeterminate")
        release_aggregation.set()
        qtbot.waitUntil(lambda: not view_model._analytics.running)
        assert not bar.property("visible")
        assert not child("cancelAnalysisButton").property("visible")
    finally:
        release_reading.set()
        release_aggregation.set()
        analytics_module.analyze_dataset = original_analyze
        view_model._offline_database_path = original_database
    wait_for_frame(qtbot)
    close_button = child("closeAnalyticsButton")
    content = compact_analytics.property("contentItem")
    assert (
        close_button.mapToItem(content, QPointF(0, close_button.height())).y()
        <= content.height()
    )
    close_button.click()
    qtbot.waitUntil(lambda: not compact_analytics.property("visible"))
    assert QMetaObject.invokeMethod(scale_selector, "activated", Q_ARG(int, 0))
    assert window.property("bodyFontSize") == initial_size
    appearance = view_model._appearance
    old_contrast = appearance.high_contrast
    old_palette = application.palette()
    palette = QPalette(old_palette)
    palette.setColor(QPalette.Window, QColor("#000000"))
    palette.setColor(QPalette.WindowText, QColor("#ffffff"))
    palette.setColor(QPalette.Highlight, QColor("#ffff00"))
    palette.setColor(QPalette.HighlightedText, QColor("#000000"))
    application.setPalette(palette)
    appearance.high_contrast = True
    appearance.highContrastChanged.emit()
    wait_for_frame(qtbot)
    assert (
        contrast_ratio(window.property("textColor"), window.property("surfaceColor"))
        >= 4.5
    )
    management = child("publicManagement")
    level = child("primaryLevel")
    old_management = management.property("checked")
    old_level = level.property("checked")
    management.setProperty("checked", True)
    level.setProperty("checked", True)
    primary_button = child("addFilterSetButton")
    assert primary_button.property("enabled")
    assert (
        contrast_ratio(
            add_filter_button_label.property("color"),
            primary_button.property("background").property("color"),
        )
        >= 4.5
    )
    management.setProperty("checked", old_management)
    level.setProperty("checked", old_level)
    appearance.high_contrast = old_contrast
    appearance.highContrastChanged.emit()
    application.setPalette(old_palette)
    window.resize(1280, 760)
    wait_for_frame(qtbot)
    disable_map_travel_suggestions(district_map)
    child("openAnalyticsButton").click()
    analytics_dialog = child("analyticsDialog")
    qtbot.waitUntil(lambda: analytics_dialog.property("visible"))
    resources = child("resourceDiagnostics")
    timer = child("resourceDiagnosticsTimer")
    assert timer.property("running")
    assert "CPU del proceso: calculando…" in resources.property("text")
    qtbot.waitUntil(
        lambda: (
            "CPU del proceso:" in resources.property("text")
            and "calculando…" not in resources.property("text")
        ),
        timeout=6000,
    )
    view_model._analytics._content = "\n".join(
        [f"Departamento {index}: {index}" for index in range(80)] + ["Último nivel"]
    )
    view_model._analytics.changed.emit()
    results = child("analyticsResultsScroll")
    results_scrollbar = child("analyticsResultsScrollBar")
    result_area = child("analyticsContent")
    wait_for_frame(qtbot)
    form = child("analyticsBodyScroll")
    assert not child("analyticsBodyScrollBar").property("visible"), (
        f"form={form.height()}, content={form.property('contentHeight')}, "
        f"results={results.height()}"
    )
    flickable = results.property("contentItem")

    def drag_to_last_result():
        assert result_area.property("height") >= result_area.property("contentHeight")
        assert results_scrollbar.property("visible")
        bar_top = results_scrollbar.mapToItem(results, QPointF(0, 0)).y()
        bar_bottom = results_scrollbar.mapToItem(
            results, QPointF(0, results_scrollbar.height())
        ).y()
        assert abs(bar_top) <= 1
        assert abs(bar_bottom - results.height()) <= 1
        bar_right = results_scrollbar.mapToItem(
            results, QPointF(results_scrollbar.width(), 0)
        ).x()
        assert abs(bar_right - results.width()) <= 1
        assert results.height() < analytics_dialog.property("height")
        resources_y = resources.mapToItem(window.contentItem(), QPointF(0, 0)).y()
        thumb = results_scrollbar.property("contentItem")
        start = thumb.mapToItem(
            window.contentItem(), QPointF(thumb.width() / 2, thumb.height() / 2)
        ).toPoint()
        end = results_scrollbar.mapToItem(
            window.contentItem(),
            QPointF(results_scrollbar.width() / 2, results_scrollbar.height() - 3),
        ).toPoint()
        qtbot.mousePress(window, Qt.LeftButton, Qt.NoModifier, start)
        qtbot.mouseMove(window, end, delay=50)
        qtbot.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, end)
        qtbot.waitUntil(
            lambda: (
                flickable.property("contentY") + flickable.property("height")
                >= flickable.property("contentHeight") - 2
            )
        )
        result_bottom = result_area.mapToItem(
            results, QPointF(0, result_area.height())
        ).y()
        assert 0 < result_bottom <= results.height() + 2
        assert (
            resources.mapToItem(window.contentItem(), QPointF(0, 0)).y() == resources_y
        )

    drag_to_last_result()
    old_y = flickable.property("contentY")
    wheel_pos = results.mapToItem(
        window.contentItem(), QPointF(results.width() / 2, results.height() / 2)
    )
    wheel = QWheelEvent(
        wheel_pos,
        QPointF(window.mapToGlobal(wheel_pos.toPoint())),
        QPoint(0, 0),
        QPoint(0, 120),
        Qt.NoButton,
        Qt.NoModifier,
        Qt.ScrollUpdate,
        False,
    )
    QCoreApplication.sendEvent(window, wheel)
    qtbot.waitUntil(lambda: flickable.property("contentY") < old_y)
    window.resize(560, 600)
    window.setProperty("textScale", 1.5)
    flickable.setProperty("contentY", 0)
    wait_for_frame(qtbot)
    drag_to_last_result()
    window.resize(1280, 760)
    window.setProperty("textScale", 1.0)
    wait_for_frame(qtbot)
    view_model._analytics._content = "Resultado corto"
    view_model._analytics.changed.emit()
    qtbot.waitUntil(lambda: not results_scrollbar.property("visible"))
    child("analyticsSourceSelector").setProperty("currentIndex", 1)
    child("startAnalysisButton").click()
    assert "No hay resultados" in child("analyticsStatus").property("text")
    child("closeAnalyticsButton").click()
    qtbot.waitUntil(lambda: not analytics_dialog.property("visible"))
    assert not timer.property("running")
    history_button.click()
    qtbot.waitUntil(lambda: history_dialog.property("visible"))
    assert child("exportHistoryWarning").property("visible") is False
    child("closeExportHistoryButton").click()
    qtbot.waitUntil(lambda: not history_dialog.property("visible"))
    assert not offline_database_summary_dialog.property("visible")
    assert district_map.property("featureCount") == view_model.property("districtCount")
    qtbot.waitUntil(
        lambda: bool(
            district_map.property("mapReady") or district_map.property("loadingError")
        ),
        timeout=35000,
    )
    assert district_map.property("mapReady"), (
        district_map.property("loadingError"),
        district_webview.property("url"),
        district_webview.property("loading"),
        district_webview.property("loadProgress"),
    )
    zoom_in = child("zoomInButton")
    zoom_out = child("zoomOutButton")
    zoom_in.forceActiveFocus()
    qtbot.keyClick(window, Qt.Key_Tab)
    assert zoom_out.property("activeFocus")
    qtbot.keyClick(window, Qt.Key_Backtab, Qt.ShiftModifier)
    assert zoom_in.property("activeFocus")
    measure_button = child("measureButton")
    measure_button.forceActiveFocus()
    assert measure_button.property("activeFocus")
    qtbot.keyClick(window, Qt.Key_Space)
    assert district_map.property("measuring")
    qtbot.keyClick(window, Qt.Key_Space)
    assert not district_map.property("measuring")
    place_search = child("mapPlaceSearch")
    place_search.forceActiveFocus()
    place_search.setProperty("text", "Lima")
    place_list = child("mapPlaceSearchList")
    qtbot.waitUntil(lambda: place_list.property("count") >= 2, timeout=10000)
    assert place_list.property("currentIndex") == 0
    place_search.setProperty("text", "miraflres")
    qtbot.waitUntil(lambda: place_list.property("count") > 0, timeout=10000)
    qtbot.keyClick(window, Qt.Key_Down)
    assert place_list.property("currentIndex") == min(
        1, place_list.property("count") - 1
    )
    qtbot.keyClick(window, Qt.Key_Up)
    assert place_list.property("currentIndex") == 0
    qtbot.keyClick(window, Qt.Key_Escape)
    assert place_search.property("text") == ""
    assert (
        0
        < district_map.property("renderedFeatureCount")
        <= district_map.property("expectedFeatureCount")
    )
    assert map_profile.property("storageName") == "eduescale-map"
    assert map_profile.property("httpUserAgent") == (
        "EduEscaleDesktop/1.0 (+https://github.com/2025je/eduescale)"
    )
    assert map_style_selector.property("count") == 8
    assert map_style_selector.property("currentText") == "Estándar OSM"
    assert live_map_style_selector.property("currentText") == "Estándar OSM"
    assert map_style_selector.property("enabled")
    style_widget = basemap_selector(qtbot, district_map)
    assert style_widget.property("width") >= 148
    assert style_widget.property("height") <= 40
    assert style_widget.property("background").property("color").alpha() == 255
    symbol_font = QRawFont(
        str(Path(sys.argv[3]).parent / "fonts" / "MaterialSymbolsOutlined.ttf"), 18
    )
    assert symbol_font.isValid()
    analytics_icons = [
        obj
        for obj in child("openAnalyticsButton").findChildren(QObject)
        if obj.property("symbolName") == "table_chart"
    ]
    assert len(analytics_icons) == 1
    symbol = analytics_icons[0].property("text")
    assert symbol and symbol_font.glyphIndexesForString(symbol)[0] != 0

    def find_visual_child(item, name):
        if item.objectName() == name:
            return item
        for nested in item.childItems():
            found = find_visual_child(nested, name)
            if found:
                return found
        return None

    for index in range(4):
        icon = find_visual_child(window.contentItem(), f"workflowStepIcon{index}")
        assert icon is not None
        symbol = icon.property("text")
        assert symbol and symbol_font.glyphIndexesForString(symbol)[0] != 0
    for popup_name in (
        "departmentComboPopup",
        "provinceComboPopup",
        "districtComboPopup",
        "mapStyleSelectorPopup",
    ):
        popup = window.findChild(QObject, popup_name)
        assert popup is not None
        assert popup.property("background").property("color").name() == "#fffefc"
        assert popup.property("background").property("radius") == 16
    map_style_popup = window.findChild(QObject, "mapStyleSelectorPopup")
    assert QMetaObject.invokeMethod(map_style_popup, "open")
    qtbot.waitUntil(lambda: map_style_popup.property("visible"))
    assert QMetaObject.invokeMethod(map_style_popup, "close")
    qtbot.waitUntil(lambda: not map_style_popup.property("visible"))
    district_features_path = Path(sys.argv[3]) / "districts_map.json"
    district_features = json.loads(district_features_path.read_text(encoding="utf-8"))[
        "features"
    ]
    district_coordinates = []

    def collect_coordinates(value):
        if isinstance(value[0], (int, float)):
            district_coordinates.append(value)
            return
        for coordinate in value:
            collect_coordinates(coordinate)

    for feature in district_features:
        collect_coordinates(feature["geometry"]["coordinates"])
    district_bounds = (
        min(point[0] for point in district_coordinates),
        min(point[1] for point in district_coordinates),
        max(point[0] for point in district_coordinates),
        max(point[1] for point in district_coordinates),
    )
    map_bounds = json.loads(district_map.property("mapBoundsJson"))
    assert district_map.property("mapZoom") <= 4, district_map.property("mapZoom")
    assert district_map.property("mapMinimumZoom") == 1
    assert map_bounds[0][0] <= district_bounds[0], (map_bounds, district_bounds)
    assert map_bounds[0][1] <= district_bounds[1], (map_bounds, district_bounds)
    assert map_bounds[1][0] >= district_bounds[2], (map_bounds, district_bounds)
    assert map_bounds[1][1] >= district_bounds[3], (map_bounds, district_bounds)
    assert len(qml_value(view_model, "mapDepartmentMetadata")) == 25
    assert len(qml_value(view_model, "mapProvinceMetadata")) == 196
    expected_district_count = len(qml_value(view_model, "districtCodes"))
    assert qml_value(window, "mapLevel") == "district"
    assert map_level_label.property("text") == "Distritos seleccionados"
    assert window.findChild(QObject, "mapAdvanceButton") is None
    assert window.findChild(QObject, "mapBackButton") is None
    wait_for_map_count(qtbot, district_map, expected_district_count)
    assert location_tabs.property("currentIndex") == 0
    assert map_location_tab.property("text") == "Distritos sugeridos"
    assert combo_location_tab.property("text") == "Por ubicación"
    assert map_location_tab_indicator.property("visible")
    assert not combo_location_tab_indicator.property("visible")
    assert map_location_tab_label.property("color").name() == "#002114"
    assert combo_location_tab_label.property("color").name() == "#1a1c1a"
    assert clear_criteria_selection_button.property("text") == "Limpiar selección"
    assert add_filter_button_label.property("color").name() == "#68736c"
    assert download_button_label.property("color").name() == "#68736c"
    assert department_combo.property("enabled")
    assert department_combo.property("count") == 3
    clear_map_button = district_map.findChild(QObject, "clearMapDistrictsButton")
    assert clear_map_button.property("visible")
    assert not clear_map_button.property("enabled")
    results_clear_button = child("liveSchoolsMap").findChild(
        QObject, "clearMapDistrictsButton"
    )
    assert not results_clear_button.property("visible")

    combo_location_tab.click()
    qtbot.waitUntil(lambda: location_tabs.property("currentIndex") == 1)
    assert not map_location_tab_indicator.property("visible")
    assert combo_location_tab_indicator.property("visible")
    assert map_location_tab_label.property("color").name() == "#1a1c1a"
    assert combo_location_tab_label.property("color").name() == "#002114"
    department_combo.setProperty("currentIndex", 1)
    assert QMetaObject.invokeMethod(department_combo, "activated", Q_ARG(int, 1))
    qtbot.waitUntil(lambda: province_combo.property("count") == 2)
    assert province_combo.property("enabled")
    province_combo.setProperty("currentIndex", 1)
    assert QMetaObject.invokeMethod(province_combo, "activated", Q_ARG(int, 1))
    qtbot.waitUntil(lambda: district_combo.property("count") == 2)
    assert district_combo.property("enabled")
    district_combo.setProperty("currentIndex", 1)
    assert QMetaObject.invokeMethod(district_combo, "activated", Q_ARG(int, 1))
    qtbot.waitUntil(lambda: district_combo.property("currentValue") == "150101")
    assert selected_district_count.property("text") == "1 distritos"
    map_location_tab.click()
    qtbot.waitUntil(lambda: location_tabs.property("currentIndex") == 0)
    assert selected_district_count.property("text") == "Todo el Perú"

    select_map_codes(qtbot, district_webview, district_map, ("150101", "130112"))
    assert qml_value(window, "selectedDepartmentCodes") == []
    assert qml_value(window, "selectedProvinceCodes") == []
    assert qml_value(window, "selectedDistrictCodes") == ["150101", "130112"]
    assert qml_value(district_map, "selectedCodes") == ["150101", "130112"]
    assert clear_map_button.property("enabled")
    qtbot.waitUntil(
        lambda: (
            json.loads(view_model.loadUiState("search")).get("districts")
            == ["150101", "130112"]
        ),
        timeout=5000,
    )
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(str, "map.jumpTo({center: [-76.5, -10], zoom: 5})"),
    )
    wait_for_web_condition(
        qtbot,
        district_webview,
        district_map,
        "Math.abs(map.getZoom() - 5) < 0.01"
        " && Math.abs(map.getCenter().lng + 76.5) < 0.01",
        "No se aplicó la cámara de prueba",
    )
    window.resize(560, 600)
    wait_for_frame(qtbot)
    page_flickable = scroll_view.property("contentItem")
    assert page_flickable.setProperty(
        "contentY",
        min(
            page_flickable.property("contentHeight") - page_flickable.height(),
            page_flickable.property("contentY") + 80,
        ),
    )
    wait_for_frame(qtbot)
    control_scroll = district_map.findChild(QObject, "mapControlScroll")
    assert control_scroll.setProperty("contentY", 0)
    wait_for_frame(qtbot)
    button_top = clear_map_button.mapToItem(control_scroll, QPointF(0, 0)).y()
    assert button_top >= 0
    assert button_top + clear_map_button.height() <= control_scroll.height()
    saved_search_count = filter_sets.property("count")
    button_center = clear_map_button.mapToItem(
        window.contentItem(),
        QPointF(clear_map_button.width() / 2, clear_map_button.height() / 2),
    ).toPoint()
    qtbot.mouseMove(window, button_center)
    qtbot.mousePress(window, Qt.LeftButton, Qt.NoModifier, button_center)
    assert clear_map_button.property("pressed"), (
        button_center,
        window.width(),
        window.height(),
        district_map.property("visible"),
        clear_map_button.property("visible"),
        clear_map_button.property("enabled"),
        scroll_view.mapToItem(window.contentItem(), QPointF(0, 0)),
        scroll_view.height(),
        action_surface.mapToItem(window.contentItem(), QPointF(0, 0)),
        child("travelDistrictSuggestionsDialog").property("visible"),
    )
    qtbot.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, button_center)
    qtbot.waitUntil(lambda: qml_value(window, "selectedDistrictCodes") == [])
    assert qml_value(district_map, "selectedCodes") == []
    assert not clear_map_button.property("enabled")
    assert department_combo.property("currentValue") == "15"
    assert province_combo.property("currentValue") == "1501"
    assert district_combo.property("currentValue") == "150101"
    assert filter_sets.property("count") == saved_search_count
    qtbot.waitUntil(
        lambda: json.loads(view_model.loadUiState("search")).get("districts") == [],
        timeout=5000,
    )
    wait_for_web_condition(
        qtbot,
        district_webview,
        district_map,
        "!map.getFeatureState({source: 'boundaries', sourceLayer: 'boundaries', id: '150101'}).selected"
        " && !map.getFeatureState({source: 'boundaries', sourceLayer: 'boundaries', id: '130112'}).selected"
        " && Math.abs(map.getZoom() - 5) < 0.01"
        " && Math.abs(map.getCenter().lng + 76.5) < 0.01",
        "La selección no se limpió o la cámara cambió",
    )
    window.resize(1280, 720)
    wait_for_frame(qtbot)
    select_map_codes(qtbot, district_webview, district_map, ("150101", "130112"))
    maximize = district_map.findChild(QObject, "selectionMapMaximizeButton")
    maximize.click()
    qtbot.waitUntil(lambda: district_map.property("maximized"))
    assert clear_map_button.property("visible")
    assert clear_map_button.property("enabled")
    clear_map_button.click()
    qtbot.waitUntil(lambda: qml_value(window, "selectedDistrictCodes") == [])
    assert not clear_map_button.property("enabled")
    maximize.click()
    qtbot.waitUntil(lambda: not district_map.property("maximized"))
    select_map_codes(qtbot, district_webview, district_map, ("150101", "130112"))
    assert QMetaObject.invokeMethod(
        window,
        "updateMapSelection",
        Q_ARG("QVariant", "province"),
        Q_ARG("QVariant", ["1501"]),
    )
    assert qml_value(window, "selectedDistrictCodes") == ["150101", "130112"]
    assert (
        window.property("filterNotice") == "El mapa solo permite seleccionar distritos."
    )

    assert QMetaObject.invokeMethod(window, "clearLocationSelection")
    qtbot.waitUntil(lambda: not qml_value(district_map, "selectedCodes"))
    wait_for_map_count(qtbot, district_map, expected_district_count)
    assert qml_value(window, "mapLevel") == "district"
    assert qml_value(window, "selectedDepartmentCodes") == []
    assert qml_value(window, "selectedProvinceCodes") == []
    assert qml_value(window, "selectedDistrictCodes") == []
    assert qml_value(district_map, "selectedCodes") == []
    assert department_combo.property("currentIndex") == 0
    assert province_combo.property("currentIndex") == 0
    assert district_combo.property("currentIndex") == 0
    assert brand_title.property("font").family() in (
        "Segoe UI Variable",
        "Segoe UI",
        "Roboto",
    )
    logo_source = brand_logo.property("source")
    assert QImageReader(":" + logo_source.path()).canRead()
    assert download_button.property("text").startswith("Revisar ")
    assert window.findChild(QObject, "downloadExcelButton") is None
    assert window.findChild(QObject, "downloadPdfButton") is None
    assert window.findChild(QObject, "downloadEduEscaleButton") is None
    assert not progress_indicator.property("visible")
    assert not status_label.property("visible")
    assert not school_wizard_review_page.property("visible")
    assert not school_wizard_page.property("visible")
    assert source_bar.property("visible")
    assert source_label.property("visible")
    assert "Fuente: Padrón de IIEE de ESCALE" in source_label.property("text")
    assert not excel_dialog.property("visible")
    assert not pdf_dialog.property("visible")
    assert not eduescale_dialog.property("visible")
    assert excel_dialog.property("defaultSuffix") == "xlsx"
    assert pdf_dialog.property("defaultSuffix") == "pdf"
    assert eduescale_dialog.property("defaultSuffix") == "eduescale"

    online_scroll_heights = {}
    for width, height in (
        (560, 600),
        (1280, 720),
        (1366, 768),
        (1600, 900),
        (1920, 1080),
    ):
        window.resize(width, height)
        wait_for_frame(qtbot)
        online_scroll_heights[width, height] = scroll_view.property("height")

        expected_columns = 1 if width < 720 else 2
        expected_workspace_columns = 1 if width < 1100 else 2
        expected_action_columns = 2 if width < 900 else 3 if width < 1200 else 4
        assert filter_grid.property("columns") == expected_columns, (
            width,
            filter_grid.property("columns"),
        )
        assert search_workspace.property("columns") == expected_workspace_columns, (
            width,
            search_workspace.property("columns"),
        )
        assert action_buttons.property("columns") == expected_action_columns
        page_has_overflow = (
            scroll_view.property("contentHeight")
            > scroll_view.property("availableHeight") + 1
        )
        assert vertical_scrollbar.property("visible") == page_has_overflow
        assert vertical_scrollbar.property("interactive")
        list_has_overflow = (
            search_list_view.property("contentHeight")
            > search_list_view.property("height") + 1
        )
        assert search_list_scrollbar.property("visible") == list_has_overflow
        assert search_list_scrollbar.property("interactive")
        page_scrollbar_right = vertical_scrollbar.mapToItem(
            scroll_view,
            QPointF(vertical_scrollbar.property("width"), 0),
        ).x()
        list_scrollbar_right = search_list_scrollbar.mapToItem(
            search_list_view,
            QPointF(search_list_scrollbar.property("width"), 0),
        ).x()
        assert page_scrollbar_right >= scroll_view.property("width") - 1, (
            width,
            page_scrollbar_right,
            scroll_view.property("width"),
        )
        assert list_scrollbar_right >= search_list_view.property("width") - 1, (
            width,
            list_scrollbar_right,
            search_list_view.property("width"),
        )
        assert not status_label.property("visible")
        assert filter_grid.property("width") > 0
        assert help_text.property("width") <= filter_grid.property("width") + 1
        criteria_top = criteria_card.mapToItem(search_workspace, QPointF(0, 0))
        searches_top = searches_card.mapToItem(search_workspace, QPointF(0, 0))
        source_top = source_bar.mapToItem(search_workspace, QPointF(0, 0))
        source_bottom = source_bar.mapToItem(
            search_workspace,
            QPointF(0, source_bar.property("height")),
        ).y()
        criteria_bottom = criteria_card.mapToItem(
            search_workspace,
            QPointF(0, criteria_card.property("height")),
        )
        criteria_right = criteria_card.mapToItem(
            search_workspace,
            QPointF(criteria_card.property("width"), 0),
        ).x()
        if expected_workspace_columns == 2:
            assert abs(criteria_top.y() - source_top.y()) <= 1
            assert criteria_right <= source_top.x() + 1
        else:
            assert criteria_bottom.y() <= source_top.y() + 1
        assert source_bottom <= searches_top.y() + 1
        assert empty_state.property("visible")
        window_content = window.contentItem()
        scroll_top = scroll_view.mapToItem(window_content, QPointF(0, 0)).y()
        header_bottom = dashboard_header.mapToItem(
            window_content,
            QPointF(0, dashboard_header.property("height")),
        ).y()
        review_button_bottom = download_button.mapToItem(
            action_surface,
            QPointF(0, download_button.property("height")),
        ).y()
        action_bottom = action_bar.mapToItem(
            window_content,
            QPointF(0, action_bar.property("height")),
        ).y()
        dashboard_bottom = dashboard_shell.mapToItem(
            window_content,
            QPointF(0, dashboard_shell.property("height")),
        ).y()
        assert scroll_top >= header_bottom
        assert source_bar.parentItem() == child("searchSidebar")
        assert (
            source_bar.mapToItem(
                scroll_view.property("contentItem"), QPointF(0, source_bar.height())
            ).y()
            <= scroll_view.property("contentHeight") + 1
        )
        assert source_bar.property("width") <= searches_card.property("width") + 1
        assert action_surface.property("height") - review_button_bottom >= 10, (
            action_surface.property("height"),
            review_button_bottom,
        )
        back_button = child("backToBaseDistrictButton")
        back_center = back_button.mapToItem(
            action_surface, QPointF(0, back_button.height() / 2)
        ).y()
        review_center = download_button.mapToItem(
            action_surface, QPointF(0, download_button.height() / 2)
        ).y()
        assert abs(back_center - review_center) <= 1
        assert abs(action_bottom - dashboard_bottom) <= 1
        if height >= 720:
            assert district_map.property("height") >= 250, (
                width,
                height,
                district_map.property("height"),
            )
        assert action_bottom <= window.height() + 1, (
            width,
            height,
            action_bottom,
            window.height(),
        )
        assert source_label.property("width") > 0, (
            width,
            source_label.property("width"),
            source_bar.property("width"),
            window.property("workflowStep"),
        )
        assert download_button.property("visible")
        for button in (download_button,):
            assert button.property("visible")
            assert button.property("height") >= 40
            assert button.property("height") <= 50, (
                button.objectName(),
                button.property("height"),
            )
            assert button.property("x") + button.property("width") <= (
                action_buttons.property("width") + 1
            )
            assert button.property("y") + button.property("height") <= (
                action_buttons.property("height") + 1
            )
        assert download_button.property("width") > 0
        assert history_button.property("visible")
        history_left = history_button.mapToItem(dashboard_header, QPointF(0, 0)).x()
        logs_right = logs_button.mapToItem(
            dashboard_header,
            QPointF(logs_button.property("width"), 0),
        ).x()
        assert history_left >= logs_right - 1
        assert district_map.property("x") >= 0
        assert district_map.property("width") > 0
        assert (
            district_map.property("x") + district_map.property("width")
            <= filter_grid.property("width") + 1
        )
        if filter_grid.property("columns") == 2:
            map_right = district_map.mapToItem(
                filter_grid,
                QPointF(district_map.property("width"), 0),
            ).x()
            controls_left = selection_controls.mapToItem(
                filter_grid,
                QPointF(0, 0),
            ).x()
            controls_right = selection_controls.mapToItem(
                filter_grid,
                QPointF(selection_controls.property("width"), 0),
            ).x()
            assert map_right <= controls_left + 1
            assert controls_right <= filter_grid.property("width") + 1
            for control in (child("addFilterSetButton"),):
                control_right = control.mapToItem(
                    selection_controls,
                    QPointF(control.property("width"), 0),
                ).x()
                assert control_right <= selection_controls.property("width") + 1, (
                    control.objectName(),
                    control_right,
                    selection_controls.property("width"),
                )
        if width == 1280 and height == 720:
            viewport = scroll_view.property("contentItem")
            viewport_height = scroll_view.property("availableHeight")
            visible_controls = (
                map_level_label,
                child("publicManagement"),
                child("publicConventionManagement"),
                child("privateManagement"),
                child("initialLevel"),
                child("primaryLevel"),
                child("secondaryLevel"),
                child("alternativeLevel"),
                child("specialLevel"),
                child("pedagogicalLevel"),
                child("artisticLevel"),
                child("technologicalLevel"),
                child("cetproLevel"),
                child("addFilterSetButton"),
            )
            map_bottom = district_map.mapToItem(
                viewport,
                QPointF(0, district_map.property("height")),
            ).y()
            assert map_bottom <= viewport_height + 1, (
                map_bottom,
                viewport_height,
                scroll_view.property("contentHeight"),
            )
            for item in visible_controls:
                bottom = item.mapToItem(
                    viewport,
                    QPointF(0, item.property("height")),
                ).y()
                assert bottom <= scroll_view.property("contentHeight") + 1, (
                    item.objectName(),
                    bottom,
                    scroll_view.property("contentHeight"),
                )
    select_map_codes(qtbot, district_webview, district_map, ("150101", "130112"))
    assert qml_value(district_map, "selectedCodes") == ["150101", "130112"]
    child("publicManagement").setProperty("checked", True)
    assert child("initialLevel")
    assert child("publicConventionManagement")
    assert child("alternativeLevel")
    assert child("specialLevel")
    assert child("pedagogicalLevel")
    assert child("artisticLevel")
    assert child("technologicalLevel")
    child("primaryLevel").setProperty("checked", True)
    child("cetproLevel").setProperty("checked", True)
    assert add_filter_button_label.property("color").name() == "#fffefc"
    assert QMetaObject.invokeMethod(window, "addFilterSet")
    assert filter_sets.property("count") == 2
    selected_codes_before_criteria_clear = qml_value(window, "selectedDistrictCodes")
    clear_criteria_selection_button.click()
    qtbot.waitUntil(lambda: not child("publicManagement").property("checked"))
    assert not child("initialLevel").property("checked")
    assert not child("primaryLevel").property("checked")
    assert not child("cetproLevel").property("checked")
    assert (
        qml_value(window, "selectedDistrictCodes")
        == selected_codes_before_criteria_clear
    )
    assert filter_sets.property("count") == 2
    window.resize(560, 600)
    wait_for_frame(qtbot)
    assert clear_criteria_selection_button.property("visible")
    subtitle = child("brandSubtitle")
    assert not subtitle.property("visible")
    assert (
        logs_button.mapToItem(dashboard_header, QPointF(logs_button.width(), 0)).x()
        <= theme_selector.mapToItem(dashboard_header, QPointF(0, 0)).x()
    )
    assert (
        action_bar.mapToItem(window.contentItem(), QPointF(0, action_bar.height())).y()
        <= window.height() + 1
    )
    window.resize(1280, 760)
    wait_for_frame(qtbot)
    place_search.forceActiveFocus()
    place_search.setProperty("text", "Lima")
    qtbot.waitUntil(lambda: place_list.property("count") >= 2, timeout=10000)
    expected_place = qml_value(place_list, "model")[1]["label"]
    qtbot.keyClick(window, Qt.Key_Down)
    qtbot.keyClick(window, Qt.Key_Return)
    assert place_search.property("text") == expected_place
    reminder_database = Path(sys.argv[2]).parent / "reminder.sqlite3"
    reminder_database.touch()
    view_model._offline_database_path = reminder_database
    view_model._database_reminder.set_metadata({"updated_at": "2000-01-01T00:00:00Z"})
    assert child("offlineDatabaseReminder").property("visible")
    child("offlineDatabaseReminderButton").click()
    confirmation = child("offlineReminderConfirmation")
    qtbot.waitUntil(lambda: confirmation.property("visible"))
    confirmation.close()
    qtbot.waitUntil(lambda: not confirmation.property("visible"))
    assert not view_model.operationRunning
