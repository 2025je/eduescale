import json
import re
import sys
from pathlib import Path

from PySide6.QtCore import (
    Q_ARG,
    QMetaObject,
    QObject,
    QPointF,
    Qt,
    QUrl,
)

from eduescale.gui.adapters import travel_jobs as travel_time_adapter

from .qml_smoke_common import (
    WorkflowStep,
    action_bar,
    add_filter_button_label,
    application,
    assert_about_accessible,
    assert_logs_accessible,
    assert_map_maximizes,
    assert_persistent_header,
    child,
    clear_saved_searches_button,
    contrast_ratio,
    disable_map_travel_suggestions,
    district_map,
    district_webview,
    download_button,
    download_button_label,
    download_runner,
    eduescale_dialog,
    excel_dialog,
    export_runner,
    filter_sets,
    help_text,
    live_map_bridge,
    live_schools_map,
    logs_button,
    open_travel_settings,
    pdf_dialog,
    qml_value,
    qml_warnings,
    school_cluster_checkbox,
    school_details_card,
    school_locations,
    school_record,
    school_wizard_cancel_button,
    school_wizard_eduescale_button,
    school_wizard_excel_button,
    school_wizard_page,
    school_wizard_pdf_button,
    school_wizard_point_count,
    school_wizard_progress,
    school_wizard_review_page,
    school_wizard_status,
    scroll_view,
    search_list_scrollbar,
    search_list_view,
    select_map_codes,
    set_origin_and_wait,
    settings,
    show_all_saved_searches_button,
    view_model,
    view_model_errors,
    wait_for_frame,
    wait_for_map_count,
    wait_for_web_condition,
    window,
)
from .qml_smoke_common import (
    wait_for_web_check as check_web,
)


def run(qtbot):
    disable_map_travel_suggestions(district_map)
    disable_map_travel_suggestions(live_schools_map)

    def wait_for_web_check(script):
        check_web(qtbot, live_webview, live_schools_map, script)

    def wait_for_live_condition(condition, message):
        wait_for_web_condition(
            qtbot, live_webview, live_schools_map, condition, message
        )

    def select_school_in_maximized_map():
        base_button = child("fullscreenBaseDistrictButton")
        assert base_button.property("visible")
        surface = live_schools_map.property("mapSurfaceItem")
        legend = live_schools_map.findChild(QObject, "travelBandsLegend")
        maximize_button = child("liveMapMaximizeButton")
        assert base_button.parentItem() == surface
        assert legend.parentItem() == surface
        assert base_button.y() >= maximize_button.y() + maximize_button.height()
        assert legend.y() >= base_button.y() + base_button.height()
        base_button.click()
        assert live_schools_map.property("waitingForTravelOrigin")
        base_button.click()
        assert not live_schools_map.property("waitingForTravelOrigin")
        assert QMetaObject.invokeMethod(
            live_map_bridge, "selectSchoolFromWeb", Q_ARG("QVariant", school_id)
        )
        qtbot.waitUntil(
            lambda: (
                live_controller.schoolMetrics.get("straight", {}).get("state")
                == "ready"
            ),
            timeout=5000,
        )
        assert live_controller.schoolMetrics["straight"]["state"] == "ready"
        assert school_details_card.property("visible")
        assert school_details_card.parentItem() == live_schools_map.property(
            "mapSurfaceItem"
        )
        travel_metrics = school_details_card.findChild(
            QObject, "schoolTravelMetricsValue"
        )
        assert "km" in travel_metrics.property("text")
        assert "min" in travel_metrics.property("text")
        child("closeSchoolDetailsButton").click()
        qtbot.waitUntil(lambda: not school_details_card.property("visible"))
        assert live_controller.schoolMetrics == {}

    qtbot.waitUntil(
        lambda: bool(
            district_map.property("mapReady") or district_map.property("loadingError")
        ),
        timeout=35000,
    )
    assert district_map.property("mapReady"), district_map.property("loadingError")
    expected_district_count = len(qml_value(view_model, "districtCodes"))
    wait_for_map_count(qtbot, district_map, expected_district_count)
    window.resize(1920, 1080)
    wait_for_frame(qtbot)
    resized_window_size = (window.width(), window.height())
    view_model.stateChanged.emit()
    assert (window.width(), window.height()) == resized_window_size
    window_content = window.contentItem()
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
    assert QMetaObject.invokeMethod(window, "addFilterSet")
    assert filter_sets.property("count") == 2
    assert "ya está en Mis búsquedas" in help_text.property("text")
    assert download_button_label.property("color").name() == "#fffefc"
    download_button.click()
    qtbot.waitUntil(lambda: school_wizard_review_page.property("visible"))
    confirmation_dialog = child("exportConfirmationDialog")
    assert not confirmation_dialog.property("visible")
    assert school_wizard_review_page.property("visible")
    assert_persistent_header(school_wizard_review_page)
    assert_logs_accessible(qtbot, logs_button)
    assert_about_accessible(qtbot)
    review_summary = child("searchReviewSummary")
    assert "primaria" in review_summary.property("text")
    original_summary = review_summary.property("text")
    review_summary.setProperty(
        "text",
        "\n".join(
            f"Búsqueda {index}: " + "departamento " * 12 for index in range(1, 101)
        ),
    )
    review_scroll = child("searchReviewScroll")
    review_scrollbar = child("searchReviewScrollBar")
    review_frame = child("searchReviewFrame")
    for width, theme, thumb_color in (
        (560, "dark", "#78d9b2"),
        (1280, "light", "#176b50"),
    ):
        view_model.setThemeMode(theme)
        window.resize(width, 600)
        wait_for_frame(qtbot)
        assert review_scroll.property("contentHeight") > review_scroll.property(
            "height"
        )
        assert review_scrollbar.property("visible")
        assert review_scrollbar.property("opacity") == 1
        assert review_scrollbar.property("contentItem").property("opacity") == 1
        assert review_scrollbar.property("visualSize") >= 0.08
        assert (
            review_scrollbar.property("height") >= review_scroll.property("height") - 1
        )
        assert review_scrollbar.property("contentItem").property("height") > 0
        assert (
            review_scrollbar.property("contentItem").property("color").name()
            == thumb_color
        )
        bar_right = review_scrollbar.mapToItem(
            review_scroll, QPointF(review_scrollbar.width(), 0)
        ).x()
        assert abs(bar_right - review_scroll.width()) <= 1, bar_right
        review_title = child("reviewTitle")
        assert_persistent_header(school_wizard_review_page)
        assert review_title.property("width") > 0
        back_button = child("backToSearchButton")
        start_button = child("startSearchButton")
        assert (
            review_frame.mapToItem(
                school_wizard_review_page, QPointF(0, review_frame.height())
            ).y()
            <= back_button.mapToItem(school_wizard_review_page, QPointF(0, 0)).y()
        )
        for button in (back_button, start_button):
            assert (
                button.mapToItem(
                    school_wizard_review_page, QPointF(button.width(), button.height())
                ).y()
                <= school_wizard_review_page.height()
            )
        review_scrollbar.setProperty("position", 0.0)
        wait_for_frame(qtbot)
        track_click = review_scrollbar.mapToItem(
            window.contentItem(),
            QPointF(review_scrollbar.width() / 2, review_scrollbar.height() - 4),
        ).toPoint()
        qtbot.mouseClick(window, Qt.LeftButton, Qt.NoModifier, track_click)
        flickable = review_scroll.property("contentItem")
        qtbot.waitUntil(lambda flickable=flickable: flickable.property("contentY") > 0)
        review_scrollbar.setProperty(
            "position", 1.0 - review_scrollbar.property("size")
        )
        qtbot.waitUntil(
            lambda flickable=flickable: (
                flickable.property("contentY") + flickable.property("height")
                >= flickable.property("contentHeight") - 1
            )
        )
    view_model.setThemeMode("system")
    review_summary.setProperty("text", original_summary)
    live_schools_map.setProperty("travelHasOrigin", True)
    live_schools_map.setProperty("travelOriginDistrict", "Lima · Lima · Lima")
    live_schools_map.setProperty("travelOriginCriterion", "Plaza de Armas")
    qtbot.waitUntil(lambda: not action_bar.property("visible"))
    with qtbot.waitSignal(download_runner.started, timeout=5000):
        child("startSearchButton").click()
    assert view_model.operationRunning, (
        view_model.statusText,
        view_model_errors,
        "\n".join(warning.toString() for warning in qml_warnings),
    )
    assert "Preparando" not in school_wizard_status.property("text"), (
        school_wizard_status.property("text"),
        qml_warnings,
    )
    assert download_runner.started_requests[0][1][0].level == ("primaria", "cetpro")
    assert [item.district_code for item in download_runner.started_requests[0][1]] == [
        "150101",
        "130112",
    ]
    cancel_button = child("cancelScrapeButton")
    assert not cancel_button.property("visible")
    assert school_wizard_page.property("visible")
    assert_persistent_header(school_wizard_page)
    assert_logs_accessible(qtbot, logs_button)
    assert school_wizard_cancel_button.property("visible")
    assert not download_button.property("visible")
    for width in (560, 1280):
        window.resize(width, 600)
        wait_for_frame(qtbot)
        assert not action_bar.property("visible")
        assert school_wizard_page.property("visible")
        assert live_schools_map.property("width") > 0
        assert live_schools_map.property("height") >= 180
        assert_persistent_header(school_wizard_page)
        wizard_title = child("schoolWizardTitle")
        assert wizard_title.property("width") > 0
        for button in (school_wizard_cancel_button,):
            assert button.property("visible")
            assert (
                button.mapToItem(
                    school_wizard_page,
                    QPointF(button.property("width"), 0),
                ).x()
                <= school_wizard_page.property("width") + 1
            )
    assert len(download_runner.started_requests) == 1
    download_output_path = download_runner.started_requests[0][0]
    assert download_output_path.name == "colegios_escale.xlsx"
    assert export_runner.started_requests == []

    download_runner.schoolsReceived.emit([school_record])
    qtbot.waitUntil(lambda: live_schools_map.property("schoolPointCount") == 1)
    assert live_schools_map.property("schoolPointCount") == 1, (
        live_schools_map.property("schoolPointCount"),
        school_locations,
        [warning.toString() for warning in qml_warnings],
    )
    assert "1 colegios con coordenadas" in school_wizard_point_count.property("text"), (
        school_wizard_point_count.property("text"),
        live_schools_map.property("schoolPointCount"),
    )
    school_id = school_locations[0]["schoolId"]
    assert QMetaObject.invokeMethod(
        live_map_bridge,
        "selectSchoolFromWeb",
        Q_ARG("QVariant", school_id),
    )
    qtbot.waitUntil(lambda: school_details_card.property("visible"))
    assert view_model.schoolDetails(school_id)["nombre"] == "Colegio Ejemplo"
    assert child("schoolDetailsName").property("text") == "Colegio Ejemplo"
    assert child("schoolDetailsAddress").property("text") == "Av. Principal"
    child("copySchoolAddressButton").click()
    assert application.clipboard().text() == "Av. Principal"
    assert child("schoolDetailsSettlement").property("text") == "Localidad"
    assert child("schoolDetailsAlumnos").property("text") == "10"
    assert child("schoolDetailsSecciones").property("text") == "2"
    assert child("schoolDetailsOfferCount").property("text") == "1 oferta"
    qr_toggle = child("schoolQrToggle")
    assert not qr_toggle.property("checked")
    assert not child("schoolGoogleMapsQr").property("visible")
    qr_toggle.click()
    qtbot.waitUntil(lambda: child("schoolGoogleMapsQr").property("visible"))
    for button_name, expected in (
        ("copySchoolCoordinatesButton", "-12.1, -77.2"),
        (
            "copyGoogleMapsLinkButton",
            "https://www.google.com/maps/search/?api=1&query=-12.1,-77.2",
        ),
        ("copyWazeLinkButton", "https://waze.com/ul?ll=-12.1,-77.2&navigate=yes"),
    ):
        child(button_name).click()
        assert application.clipboard().text() == expected
    for name in ("schoolGoogleMapsQr", "schoolWazeQr"):
        image = child(name)
        assert image.property("visible")
        assert image.property("source").toString().startswith("data:image/png;base64,")
        qtbot.waitUntil(
            lambda image=image: image.property("sourceSize").width() != 0,
            timeout=5000,
        )
        assert image.property("sourceSize").width() > 0, (
            image.property("status"),
            [warning.toString() for warning in qml_warnings],
        )
    qr_toggle.click()
    qtbot.waitUntil(lambda: not child("schoolGoogleMapsQr").property("visible"))
    assert (
        0 < school_details_card.property("height") < live_schools_map.property("height")
    )
    assert qml_value(district_map, "selectedCodes") == ["150101", "130112"]
    child("closeSchoolDetailsButton").click()
    qtbot.waitUntil(lambda: not school_details_card.property("visible"))

    qtbot.waitUntil(lambda: bool(live_schools_map.property("mapReady")), timeout=15000)
    live_webview = child("liveSchoolsMapWebView")
    base_button = child("chooseBaseDistrictButton")
    assert base_button.property("visible")
    assert base_button.property("enabled")
    assert QMetaObject.invokeMethod(
        live_webview,
        "runJavaScript",
        Q_ARG(str, "window.mapTestScripts.showLimaForBaseDistrict()"),
    )
    wait_for_live_condition(
        "window.mapTestScripts.hasLimaDistrictOutline()",
        "Los límites distritales deben ser visibles en el mapa de resultados",
    )
    base_button.click()
    qtbot.waitUntil(lambda: live_schools_map.property("waitingForTravelOrigin"))
    assert "Haz clic" in child("baseDistrictStatus").property("text")
    wait_for_live_condition(
        "window.mapTestScripts.baseDistrictPickActive()",
        "Debe activarse la selección del distrito base",
    )
    base_button.click()
    assert not live_schools_map.property("waitingForTravelOrigin")
    wait_for_live_condition(
        "!window.mapTestScripts.baseDistrictPickActive()",
        "Debe poder cancelarse la selección del distrito base",
    )
    base_button.click()
    wait_for_live_condition(
        "window.mapTestScripts.baseDistrictPickActive()",
        "Debe reactivarse la selección del distrito base",
    )
    assert QMetaObject.invokeMethod(
        live_webview,
        "runJavaScript",
        Q_ARG(str, "window.mapTestScripts.clickLimaForBaseDistrict()"),
    )
    qtbot.waitUntil(
        lambda: (
            not live_schools_map.property("waitingForTravelOrigin")
            and "LIMA" in live_schools_map.property("travelOriginDistrict").upper()
            and bool(live_schools_map.property("travelOriginCriterion"))
        ),
        timeout=10000,
    )
    assert "Cambiar distrito base" == base_button.property("text")
    wait_for_live_condition(
        'JSON.parse(window.searchPlaces("Colegio Ejemplo")).some(item => item.label === "Colegio Ejemplo")',
        "El colegio debe estar disponible para búsqueda",
    )
    school_search = child("liveMapPlaceSearch")
    school_search.forceActiveFocus()
    school_search.setProperty("text", "colegio ejemlo")
    school_results = child("liveMapPlaceSearchList")
    qtbot.waitUntil(
        lambda: any(
            item.get("label") == "Colegio Ejemplo"
            for item in (qml_value(school_results, "model") or [])
        ),
        timeout=10000,
    )
    school_search.setProperty("text", "")

    school_batch_sizes = []
    live_schools_map.schoolLocationsBatchSent.connect(school_batch_sizes.append)
    live_schools_map.clearSchoolLocations()
    qtbot.waitUntil(lambda: live_schools_map.property("schoolPointCount") == 0)
    large_school_batch = [
        {
            "schoolId": "batch-" + str(index),
            "longitud": -81.3 if index == 0 else -68.7 if index == 1 else -77.2,
            "latitud": -18.3 if index == 0 else -0.05 if index == 1 else -12.1,
        }
        for index in range(1201)
    ]
    live_cluster_checkbox = school_cluster_checkbox(qtbot, live_schools_map)
    live_layers = live_schools_map.property("layerManager")
    assert live_layers is not None

    def schools_visible():
        return bool(live_layers.property("schoolsVisible"))

    def toggle_schools():
        live_layers.setSchoolsVisible(not schools_visible())

    assert live_cluster_checkbox.property("visible")
    assert schools_visible()
    for width in (560, 1280):
        window.resize(width, 600)
        wait_for_frame(qtbot)
    assert live_cluster_checkbox.property("visible")
    assert not live_cluster_checkbox.property("checked")
    qtbot.waitUntil(lambda: bool(live_schools_map.property("mapReady")), timeout=10000)
    assert live_schools_map.property("mapReady"), live_schools_map.property(
        "loadingError"
    )
    live_webview = child("liveSchoolsMapWebView")
    wait_for_web_check("window.mapTestScripts.checkClusteringInitiallyDisabled()")
    toggle_schools()
    assert not schools_visible()
    assert not live_cluster_checkbox.property("enabled")
    live_schools_map.appendSchoolLocations(large_school_batch)
    qtbot.waitUntil(lambda: bool(school_batch_sizes), timeout=10000)
    assert school_batch_sizes
    assert live_cluster_checkbox.setProperty("checked", True)
    assert live_cluster_checkbox.property("checked")
    qtbot.waitUntil(
        lambda: not (sum(school_batch_sizes) < len(large_school_batch)), timeout=10000
    )
    assert sum(school_batch_sizes) == len(large_school_batch), (
        school_batch_sizes,
        qml_value(live_schools_map, "pendingSchoolBatches"),
        live_schools_map.property("mapReady"),
    )
    assert all(0 < size <= 500 for size in school_batch_sizes), school_batch_sizes
    wait_for_web_check("window.mapTestScripts.checkHiddenSchoolBatch()")
    toggle_schools()
    assert schools_visible()
    assert live_cluster_checkbox.property("checked")
    assert live_cluster_checkbox.property("enabled")
    assert live_cluster_checkbox.setProperty("checked", False)
    assert not live_cluster_checkbox.property("checked")

    database_path = Path(sys.argv[2]).parent / "schools.sqlite3"
    download_runner.completed.emit(str(database_path), 1, 1, 1)
    assert window.property("workflowStep") == WorkflowStep.RESULTS
    quality_summary = child("schoolDataQualitySummary")
    assert quality_summary.property("visible")
    assert "colegios sin coordenadas válidas" in quality_summary.property("text")
    assert not live_schools_map.property("autoSuggestTravelDistricts")
    qtbot.waitUntil(
        lambda: bool(live_schools_map.property("schoolMapBoundsJson")), timeout=10000
    )
    assert live_schools_map.property("schoolMapBoundsJson"), (
        live_schools_map.property("schoolPointCount"),
        live_schools_map.property("schoolFitPending"),
        qml_value(live_schools_map, "pendingSchoolBatches"),
        live_schools_map.property("mapReady"),
        live_schools_map.property("schoolMode"),
        live_schools_map.property("loadingError"),
        window.property("schoolWizardState"),
    )
    school_map_bounds = json.loads(live_schools_map.property("schoolMapBoundsJson"))
    assert school_map_bounds[0][0] <= min(
        location["longitud"] for location in large_school_batch
    )
    assert school_map_bounds[0][1] <= min(
        location["latitud"] for location in large_school_batch
    )
    assert school_map_bounds[1][0] >= max(
        location["longitud"] for location in large_school_batch
    )
    assert school_map_bounds[1][1] >= max(
        location["latitud"] for location in large_school_batch
    )
    live_webview = child("liveSchoolsMapWebView")
    assert QMetaObject.invokeMethod(
        live_webview,
        "runJavaScript",
        Q_ARG(str, "travelLayer.setOrigin([-77.2, -12.1])"),
    )
    qtbot.waitUntil(
        lambda: (
            live_schools_map.property("travelHasOrigin")
            and abs(live_schools_map.property("travelLatitude") - (-12.1)) < 0.00001
            and abs(live_schools_map.property("travelLongitude") - (-77.2)) < 0.00001
        ),
        timeout=5000,
    )
    live_controller = view_model._travel_times.results_controller
    open_travel_settings(live_schools_map)
    qtbot.waitUntil(
        lambda: (
            live_schools_map.findChild(QObject, "travelStraightCheckBox") is not None
        ),
        timeout=5000,
    )
    live_straight_checkbox = live_schools_map.findChild(
        QObject, "travelStraightCheckBox"
    )
    live_road_checkbox = live_schools_map.findChild(QObject, "travelRoadCheckBox")
    assert live_straight_checkbox.property("checked")
    assert live_road_checkbox.property("checked")
    assert live_schools_map.findChild(QObject, "calculateTravelButton") is None
    live_road_checkbox.click()
    qtbot.waitUntil(
        lambda: live_controller.hasArea and not live_controller.busy, timeout=5000
    )
    assert live_controller.hasArea
    wait_for_web_check("window.mapTestScripts.waitForResultsArea()")

    if sys.version_info >= (3, 12):
        road_graph = view_model._travel_times._graph
        road_graph.path.parent.mkdir(parents=True, exist_ok=True)
        road_graph.path.touch()
        road_graph.stateChanged.emit()
        original_road_area = travel_time_adapter.road_area

        def fake_live_road_area(
            _graph,
            origin,
            minutes,
            _transport,
            _cancelled,
            *,
            cache,
            timings,
            bands=False,
        ):
            timings(0.1, 0.2)
            if bands:
                features = []
                for band in (4, 3, 2, 1):
                    feature = travel_time_adapter.straight_line_area(
                        origin, minutes * 60 * band / 4, 20
                    )
                    feature["properties"]["travelBand"] = band
                    features.append(feature)
                return {"type": "FeatureCollection", "features": features}
            return {
                "type": "FeatureCollection",
                "features": [
                    travel_time_adapter.straight_line_area(origin, minutes * 60, 20)
                ],
            }

        travel_time_adapter.road_area = fake_live_road_area
        try:
            live_road_checkbox.click()
            qtbot.waitUntil(
                lambda: (
                    live_controller.hasArea
                    and not live_controller.busy
                    and bool(live_controller.timings)
                ),
                timeout=10000,
            )
            assert live_controller.timings.get("calculation") == 0.2, (
                live_controller.status
            )
            wait_for_live_condition(
                "travelLayer.area && travelLayer.roadArea && travelLayer.roadCircle"
                " && map.getLayer('travel-area-fill')"
                " && map.getLayer('travel-road-area-fill')"
                " && map.getLayer('travel-road-circle-outline')",
                "No se dibujaron ambas áreas",
            )
            bands_checkbox = live_schools_map.findChild(QObject, "travelBandsCheckBox")
            legend = live_schools_map.findChild(QObject, "travelBandsLegend")
            bands_checkbox.click()
            qtbot.waitUntil(
                lambda: legend.property("visible") and not live_controller.busy,
                timeout=10000,
            )
            wait_for_live_condition(
                "travelLayer.roadArea && travelLayer.roadArea.features.length === 4"
                " && travelLayer.roadRadius && !travelLayer.roadCircle",
                "No se mostraron las zonas por tiempo en resultados",
            )
            bands_checkbox.click()
            qtbot.waitUntil(
                lambda: not legend.property("visible") and not live_controller.busy,
                timeout=10000,
            )
            wait_for_live_condition(
                "travelLayer.roadArea && travelLayer.roadCircle && !travelLayer.roadRadius",
                "No se restauró el área vial de resultados",
            )
            set_origin_and_wait(
                qtbot, live_webview, live_schools_map, live_controller, -77.1, -12.0
            )
            wait_for_web_check("window.mapTestScripts.checkRoadCircleRadius()")
            set_origin_and_wait(
                qtbot, live_webview, live_schools_map, live_controller, -77.2, -12.1
            )
            wait_for_web_check(
                "window.mapTestScripts.checkRoadCircleAfterStyleChange()"
            )
            live_straight_checkbox.click()
            qtbot.waitUntil(
                lambda: live_controller.hasArea and not live_controller.busy,
                timeout=10000,
            )
            assert live_controller.hasArea, live_controller.status
            wait_for_live_condition(
                "travelLayer.area === null && travelLayer.roadArea && travelLayer.roadCircle",
                "No se desactivó el área lineal",
            )
            live_straight_checkbox.click()
            qtbot.waitUntil(
                lambda: live_controller.hasArea and not live_controller.busy,
                timeout=10000,
            )
            assert live_controller.hasArea, live_controller.status
            previous_request = live_controller._request_id
            live_road_checkbox.click()
            qtbot.waitUntil(
                lambda: (
                    live_controller._request_id > previous_request
                    and live_controller.hasArea
                    and not live_controller.busy
                ),
                timeout=10000,
            )
            wait_for_live_condition(
                "travelLayer.area && travelLayer.roadArea === null && travelLayer.roadCircle === null",
                "No se desactivó el área por carretera",
            )
            live_straight_checkbox.click()
            qtbot.waitUntil(lambda: not live_controller.hasArea, timeout=5000)
            wait_for_live_condition(
                "travelLayer.area === null && travelLayer.roadArea === null"
                " && travelLayer.roadCircle === null",
                "No se desactivaron ambas áreas",
            )
            live_straight_checkbox.click()
            qtbot.waitUntil(
                lambda: live_controller.hasArea and not live_controller.busy,
                timeout=10000,
            )
            assert live_controller.hasArea, live_controller.status
        finally:
            travel_time_adapter.road_area = original_road_area
            road_graph.path.unlink()
            road_graph.stateChanged.emit()

    live_cluster_checkbox = school_cluster_checkbox(qtbot, live_schools_map)
    assert live_cluster_checkbox.property("visible")
    assert not live_cluster_checkbox.property("checked")
    wait_for_live_condition(
        "!schoolLayer.clustering && map.getLayer('school-clusters')"
        " && map.getLayer('school-points')"
        " && !map.queryRenderedFeatures({layers: ['school-clusters']}).length"
        " && map.queryRenderedFeatures({layers: ['school-points']}).length >= 1000",
        "Los colegios deben aparecer desagrupados por defecto",
    )
    live_cluster_checkbox.click()
    assert live_cluster_checkbox.property("checked")
    wait_for_web_check("window.mapTestScripts.waitForClusteredSchools()")
    toggle_schools()
    assert not schools_visible()
    assert live_cluster_checkbox.property("checked")
    assert not live_cluster_checkbox.property("enabled")
    assert live_controller.hasArea
    wait_for_web_check("window.mapTestScripts.checkHiddenSchoolsAfterStyleChange()")
    toggle_schools()
    assert schools_visible()
    assert live_cluster_checkbox.property("checked")
    assert live_cluster_checkbox.property("enabled")
    wait_for_web_check("window.mapTestScripts.waitForVisibleClusters()")
    live_cluster_checkbox.click()
    assert not live_cluster_checkbox.property("checked")
    wait_for_web_check("window.mapTestScripts.waitForUnclusteredSchools()")

    set_origin_and_wait(
        qtbot, live_webview, live_schools_map, live_controller, -75, -12.1
    )
    set_origin_and_wait(
        qtbot, live_webview, live_schools_map, live_controller, -77.2, -12.1
    )
    assert not child("travelDistrictSuggestionsDialog").property("visible")
    assert_map_maximizes(
        qtbot,
        live_schools_map,
        live_webview,
        "liveMapMaximizeButton",
        select_school_in_maximized_map,
    )
    assert live_controller.hasArea
    assert school_details_card.parentItem() == live_schools_map.property(
        "mapSurfaceItem"
    )
    assert live_schools_map.findChild(QObject, "travelMethod") is None
    assert QMetaObject.invokeMethod(live_schools_map, "invalidateTravel")
    assert QMetaObject.invokeMethod(
        live_map_bridge, "selectSchoolFromWeb", Q_ARG("QVariant", school_id)
    )
    qtbot.waitUntil(lambda: school_details_card.property("visible"))
    metrics_label = school_details_card.findChild(QObject, "schoolTravelMetricsValue")
    live_road_checkbox.click()
    qtbot.waitUntil(
        lambda: (
            not (
                live_controller.schoolMetrics.get("straight", {}).get("state")
                != "ready"
                or live_controller.schoolMetrics.get("road", {}).get("state") != "error"
            )
        ),
        timeout=5000,
    )
    assert "Línea recta:" in metrics_label.property("text")
    assert "Por carretera:" in metrics_label.property("text")
    assert "km" in metrics_label.property("text")
    assert "rutas por carretera requieren" in metrics_label.property("text") or (
        "Descarga primero la red vial" in metrics_label.property("text")
    )

    if sys.version_info >= (3, 12):
        road_graph = view_model._travel_times._graph
        original_road_metrics = travel_time_adapter.road_metrics
        original_road_area = travel_time_adapter.road_area
        travel_time_adapter.road_metrics = lambda *args, **kwargs: (17.5, 1200.0)
        travel_time_adapter.road_area = fake_live_road_area
        try:
            road_graph.path.touch()
            road_graph.stateChanged.emit()
            qtbot.waitUntil(
                lambda: (
                    live_controller.schoolMetrics.get("road", {}).get("state")
                    == "ready"
                ),
                timeout=5000,
            )
            assert "Por carretera: 17.5 km · 20 min" in metrics_label.property("text")
            live_straight_checkbox.click()
            qtbot.waitUntil(
                lambda: (
                    live_controller.schoolMetrics.get("road", {}).get("state")
                    == "ready"
                ),
                timeout=5000,
            )
            assert "Línea recta:" not in metrics_label.property("text")
            assert "Por carretera:" in metrics_label.property("text")
            live_road_checkbox.click()
            qtbot.waitUntil(
                lambda: "Selecciona al menos un área" in metrics_label.property("text")
            )
            live_straight_checkbox.click()
            qtbot.waitUntil(
                lambda: (
                    live_controller.schoolMetrics.get("straight", {}).get("state")
                    == "ready"
                ),
                timeout=5000,
            )
            assert "Línea recta:" in metrics_label.property("text")
            assert "Por carretera:" not in metrics_label.property("text")
        finally:
            travel_time_adapter.road_metrics = original_road_metrics
            travel_time_adapter.road_area = original_road_area
            road_graph.path.unlink()
            road_graph.stateChanged.emit()
    child("closeSchoolDetailsButton").click()
    qtbot.waitUntil(lambda: not school_details_card.property("visible"))
    live_controller.invalidate()
    live_schools_map.clearSchoolLocations()
    qtbot.waitUntil(lambda: live_schools_map.property("schoolPointCount") == 0)
    assert school_wizard_page.property("visible")
    assert_persistent_header(school_wizard_page)
    assert_logs_accessible(qtbot, logs_button)
    assert not school_wizard_progress.property("visible")
    assert school_wizard_excel_button.property("visible")
    assert school_wizard_pdf_button.property("visible")
    assert school_wizard_eduescale_button.property("visible")
    assert "Datos listos para exportar" in school_wizard_status.property("text")
    default_export_path = view_model._exports.output_path
    assert default_export_path is not None
    assert re.fullmatch(
        r"colegios_escale_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(?:_\d+)?\.xlsx",
        default_export_path.name,
    )
    assert Path(excel_dialog.property("currentFile").toLocalFile()) == (
        default_export_path
    )
    assert Path(eduescale_dialog.property("currentFile").toLocalFile()) == (
        default_export_path.with_suffix(".eduescale")
    )
    assert Path(pdf_dialog.property("currentFile").toLocalFile()) == (
        default_export_path.with_suffix(".pdf")
    )
    child("schoolWizardCloseButton").click()
    qtbot.waitUntil(lambda: not school_wizard_page.property("visible"))
    assert view_model.property("exportsAvailable")
    assert window.findChild(QObject, "downloadExcelButton") is None
    assert window.findChild(QObject, "downloadPdfButton") is None
    assert window.findChild(QObject, "downloadEduEscaleButton") is None

    live_schools_map.setProperty("travelOriginCriterion", "")
    window.setProperty("pendingAction", "excel")
    window.setProperty("pendingEduEscalePassword", "temporal")
    assert QMetaObject.invokeMethod(window, "openPendingConfirmation")
    error_dialog = child("errorDialog")
    qtbot.waitUntil(lambda: error_dialog.property("visible"))
    assert error_dialog.property("title") == "Selecciona un distrito base"
    assert window.property("pendingEduEscalePassword") == ""
    assert QMetaObject.invokeMethod(error_dialog, "close")
    live_schools_map.setProperty("travelHasOrigin", True)
    live_schools_map.setProperty("travelLatitude", -12.0)
    live_schools_map.setProperty("travelLongitude", -77.0)
    live_schools_map.setProperty("travelOriginDistrict", "Lima · Lima · Lima")
    live_schools_map.setProperty("travelOriginCriterion", "Plaza de Armas")

    for kind, suffix in (("excel", ".xlsx"), ("pdf", ".pdf")):
        selected_path = default_export_path.parent / ("maps" + suffix)
        window.setProperty("pendingAction", kind)
        window.setProperty(
            "pendingOutputUrl", QUrl.fromLocalFile(str(selected_path)).toString()
        )
        assert QMetaObject.invokeMethod(window, "openPendingConfirmation")
        qtbot.waitUntil(lambda: confirmation_dialog.property("visible"))
        maps_checkbox = child("googleMapsCheckBox")
        assert maps_checkbox.property("visible")
        assert maps_checkbox.property("checked") == (kind == "pdf")
        maps_checkbox.setProperty("checked", True)
        child("confirmActionButton").click()
        qtbot.waitUntil(
            lambda kind=kind: (
                bool(export_runner.started_requests)
                and export_runner.started_requests[-1][0] == kind
            )
        )
        assert export_runner.started_requests[-1][:-1] == (
            kind,
            database_path,
            selected_path,
            True,
        )
        options = export_runner.started_requests[-1][-1]
        assert options.origin.nombre == "Lima · Lima · Lima"
        assert options.distance == "straight"
        view_model._exports.running = False
        view_model.stateChanged.emit()

    window.setProperty("pendingAction", "eduescale")
    window.setProperty(
        "pendingOutputUrl", QUrl.fromLocalFile(str(default_export_path)).toString()
    )
    assert QMetaObject.invokeMethod(window, "openPendingConfirmation")
    qtbot.waitUntil(lambda: confirmation_dialog.property("visible"))
    assert not child("googleMapsCheckBox").property("visible")
    assert not child("googleMapsCheckBox").property("checked")
    child("cancelConfirmationButton").click()
    qtbot.waitUntil(lambda: not confirmation_dialog.property("visible"))
    export_runner.started_requests.clear()

    options_dialog = child("eduEscaleOptionsDialog")
    protected_path = default_export_path.parent / "protegido.eduescale"
    options_dialog.setProperty(
        "outputUrl", QUrl.fromLocalFile(str(protected_path)).toString()
    )
    assert QMetaObject.invokeMethod(options_dialog, "open")
    qtbot.waitUntil(lambda: options_dialog.property("visible"))
    child("protectEduEscaleCheckBox").setProperty("checked", True)
    password = child("eduEscalePasswordField")
    confirmation = child("eduEscalePasswordConfirmationField")
    password.setProperty("text", "corta")
    child("confirmEduEscaleOptionsButton").click()
    assert "8 caracteres" in options_dialog.property("validationMessage")
    password.setProperty("text", "clave-prueba")
    confirmation.setProperty("text", "diferente")
    child("confirmEduEscaleOptionsButton").click()
    assert "no coinciden" in options_dialog.property("validationMessage")
    confirmation.setProperty("text", "clave-prueba")
    child("confirmEduEscaleOptionsButton").click()
    qtbot.waitUntil(lambda: not options_dialog.property("visible"))
    assert password.property("text") == ""
    assert confirmation.property("text") == ""
    qtbot.waitUntil(lambda: confirmation_dialog.property("visible"))
    child("confirmActionButton").click()
    qtbot.waitUntil(lambda: bool(export_runner.started_requests))
    assert export_runner.started_requests[-1][:-1] == (
        "eduescale",
        database_path,
        protected_path,
        "clave-prueba",
        False,
    )
    assert export_runner.started_requests[-1][-1].origin.nombre == "Lima · Lima · Lima"
    assert window.property("pendingEduEscalePassword") == ""
    view_model._exports.running = False
    view_model.stateChanged.emit()
    export_runner.started_requests.clear()

    compressed_path = default_export_path.parent / "comprimido.eduescale"
    options_dialog.setProperty(
        "outputUrl", QUrl.fromLocalFile(str(compressed_path)).toString()
    )
    assert QMetaObject.invokeMethod(options_dialog, "open")
    qtbot.waitUntil(lambda: options_dialog.property("visible"))
    child("protectEduEscaleCheckBox").setProperty("checked", False)
    child("compressEduEscaleCheckBox").setProperty("checked", True)
    child("confirmEduEscaleOptionsButton").click()
    qtbot.waitUntil(lambda: confirmation_dialog.property("visible"))
    child("confirmActionButton").click()
    qtbot.waitUntil(lambda: bool(export_runner.started_requests))
    assert export_runner.started_requests[-1][:-1] == (
        "eduescale",
        database_path,
        compressed_path,
        None,
        True,
    )
    assert export_runner.started_requests[-1][-1].origin.nombre == "Lima · Lima · Lima"
    view_model._exports.running = False
    view_model.stateChanged.emit()
    export_runner.started_requests.clear()

    assert export_runner.started_requests == []
    chosen_excel_path = default_export_path.parent / "colegios-personalizado.xlsx"
    view_model.exportExcelFile(QUrl.fromLocalFile(str(chosen_excel_path)).toString())
    assert export_runner.started_requests[-1] == (
        "excel",
        database_path,
        chosen_excel_path,
    )
    view_model._exports.running = False
    view_model.stateChanged.emit()
    eduescale_path = default_export_path.parent / "colegios-compartir.eduescale"
    view_model.exportEduEscaleFile(QUrl.fromLocalFile(str(eduescale_path)).toString())
    assert export_runner.started_requests[-1] == (
        "eduescale",
        database_path,
        eduescale_path,
    )
    view_model._exports.running = False
    view_model.stateChanged.emit()
    pdf_path = default_export_path.parent / "colegios-informe.pdf"
    view_model.exportPdfFile(QUrl.fromLocalFile(str(pdf_path)).toString())
    assert export_runner.started_requests[-1] == (
        "pdf",
        database_path,
        pdf_path,
    )
    view_model._exports.running = False
    view_model.stateChanged.emit()

    for levels in (
        (True, False, False),
        (False, True, False),
        (False, False, True),
        (True, True, True),
    ):
        child("primaryLevel").setProperty("checked", levels[0])
        child("secondaryLevel").setProperty("checked", levels[1])
        child("cetproLevel").setProperty("checked", levels[2])
        assert QMetaObject.invokeMethod(window, "addFilterSet")
    for management in ((False, True), (True, True)):
        child("publicManagement").setProperty("checked", management[0])
        child("privateManagement").setProperty("checked", management[1])
        for levels in (
            (True, False, False),
            (False, True, False),
            (False, False, True),
        ):
            child("primaryLevel").setProperty("checked", levels[0])
            child("secondaryLevel").setProperty("checked", levels[1])
            child("cetproLevel").setProperty("checked", levels[2])
            assert QMetaObject.invokeMethod(window, "addFilterSet")
    wait_for_frame(qtbot)
    assert filter_sets.property("count") >= 20
    assert show_all_saved_searches_button.property("enabled")
    show_all_saved_searches_button.click()
    all_searches_dialog = child("allSavedSearchesDialog")
    all_searches_list = child("allSavedSearchesListView")
    all_searches_scrollbar = child("allSavedSearchesScrollBar")
    qtbot.waitUntil(lambda: all_searches_dialog.property("visible"))
    wait_for_frame(qtbot)
    assert all_searches_list.property("count") == filter_sets.property("count")
    assert all_searches_list.property("contentHeight") > all_searches_list.property(
        "height"
    )
    assert all_searches_scrollbar.property("visible")
    child("closeAllSavedSearchesDialogButton").click()
    qtbot.waitUntil(lambda: not all_searches_dialog.property("visible"))
    assert search_list_view.property("contentHeight") > search_list_view.property(
        "height"
    )
    for _ in range(20):
        search_list_view.setProperty(
            "contentY", search_list_view.property("contentHeight")
        )
        wait_for_frame(qtbot)
        if (
            search_list_view.property("contentY") + search_list_view.property("height")
            >= search_list_view.property("contentHeight") - 1
        ):
            break
    assert search_list_view.property("contentY") > 0
    assert (
        search_list_view.property("contentY") + search_list_view.property("height")
        >= search_list_view.property("contentHeight") - 1
    ), (
        search_list_view.property("contentY"),
        search_list_view.property("height"),
        search_list_view.property("contentHeight"),
    )
    assert search_list_scrollbar.property("position") >= (
        1 - search_list_scrollbar.property("size") - 0.01
    )
    assert search_list_scrollbar.property("visible")
    assert search_list_scrollbar.property("active")

    page_flickable = scroll_view.property("contentItem")
    action_bar_y = action_bar.mapToItem(window_content, QPointF(0, 0)).y()
    page_flickable.setProperty(
        "contentY",
        scroll_view.property("contentHeight") - scroll_view.property("availableHeight"),
    )
    wait_for_frame(qtbot)
    assert (
        abs(action_bar.mapToItem(window_content, QPointF(0, 0)).y() - action_bar_y) <= 1
    )
    assert view_model.property("exportsAvailable")

    theme_selector = child("themeModeSelector")
    light_canvas = window.property("canvasColor")
    assert theme_selector.property("iconNames").toVariant() == [
        "brightness_auto",
        "light_mode",
        "dark_mode",
    ]
    assert theme_selector.property("currentText") == "Sistema"
    assert QMetaObject.invokeMethod(theme_selector, "activated", Q_ARG(int, 2))
    qtbot.waitUntil(lambda: view_model.darkTheme is True)
    assert view_model.themeMode == "dark"
    assert theme_selector.property("currentText") == "Oscuro"
    assert window.property("canvasColor") != light_canvas
    assert settings.value("appearance/themeMode") == "dark"

    def check_appearance():
        header_background = child("dashboardHeader").property("background")
        source = child("sourceBar")
        primary_background = download_button.property("background")
        combo_background = theme_selector.property("background")
        assert header_background.property("color") == window.property("surfaceColor")
        assert header_background.property("radius") > 0
        assert source.property("color") == window.property("surfaceColor")
        assert source.property("radius") > 0
        assert (
            window.property("primaryColor").name()
            in child("sourceLabel").property("text").lower()
        )
        assert combo_background.property("color") == window.property(
            "subtleSurfaceColor"
        )
        assert (
            combo_background.property("radius")
            == combo_background.property("height") / 2
        )
        assert (
            primary_background.property("radius")
            == primary_background.property("height") / 2
        )
        assert (
            contrast_ratio(
                window.property("textColor"), window.property("surfaceColor")
            )
            >= 4.5
        )
        assert (
            contrast_ratio(
                download_button_label.property("color"),
                primary_background.property("color"),
            )
            >= 4.5
        )

    wait_for_frame(qtbot)
    check_appearance()
    assert QMetaObject.invokeMethod(theme_selector, "activated", Q_ARG(int, 1))
    qtbot.waitUntil(lambda: view_model.darkTheme is False)
    assert theme_selector.property("currentText") == "Claro"
    assert view_model.themeMode == "light"
    wait_for_frame(qtbot)
    check_appearance()
    criteria_before_search_clear = {
        name: child(name).property("checked")
        for name in (
            "publicManagement",
            "publicConventionManagement",
            "privateManagement",
            "initialLevel",
            "primaryLevel",
            "secondaryLevel",
            "alternativeLevel",
            "specialLevel",
            "pedagogicalLevel",
            "artisticLevel",
            "technologicalLevel",
            "cetproLevel",
        )
    }
    districts_before_search_clear = qml_value(window, "selectedDistrictCodes")
    clear_saved_searches_button.click()
    qtbot.waitUntil(lambda: filter_sets.property("count") == 0)
    assert not clear_saved_searches_button.property("enabled")
    assert not show_all_saved_searches_button.property("enabled")
    assert qml_value(window, "selectedDistrictCodes") == districts_before_search_clear
    assert {
        name: child(name).property("checked") for name in criteria_before_search_clear
    } == criteria_before_search_clear
