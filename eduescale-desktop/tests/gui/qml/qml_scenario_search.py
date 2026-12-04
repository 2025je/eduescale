import json
import re
import sys
import time
from pathlib import Path

from PySide6.QtCore import (
    Q_ARG,
    QMetaObject,
    QObject,
    QPointF,
    Qt,
    QUrl,
)
from PySide6.QtTest import QTest
from qml_smoke_common import (
    action_bar,
    add_filter_button_label,
    application,
    assert_about_accessible,
    assert_logs_accessible,
    assert_map_maximizes,
    assert_persistent_header,
    child,
    clear_saved_searches_button,
    district_map,
    district_webview,
    download_button,
    eduescale_dialog,
    excel_dialog,
    export_runner,
    filter_sets,
    help_text,
    live_map_bridge,
    live_schools_map,
    logs_button,
    pdf_dialog,
    qml_value,
    qml_warnings,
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
    scrape_button_label,
    scrape_runner,
    scroll_view,
    search_list_scrollbar,
    search_list_view,
    select_map_codes,
    set_origin_and_wait,
    settings,
    show_all_saved_searches_button,
    view_model,
    view_model_errors,
    wait_for_map_count,
    window,
)

from eduescale.gui.adapters import travel_time as travel_time_adapter


def run():
    district_map.setProperty("autoSuggestTravelDistricts", False)
    live_schools_map.setProperty("autoSuggestTravelDistricts", False)

    def wait_for_web_check(script):
        previous_district = live_schools_map.property("travelOriginDistrict")
        marker = "__web_check_complete__"
        assert QMetaObject.invokeMethod(
            live_webview,
            "runJavaScript",
            Q_ARG(
                str,
                "(async () => { await ("
                + script
                + "); bridge.setTravelOriginDistrictFromWeb("
                + json.dumps(marker)
                + "); })().catch(error => bridge.reportMapError(error.message));",
            ),
        )
        deadline = time.monotonic() + 15
        while (
            live_schools_map.property("travelOriginDistrict") != marker
            and time.monotonic() < deadline
        ):
            application.processEvents()
            time.sleep(0.025)
        assert live_schools_map.property("travelOriginDistrict") == marker
        assert not live_schools_map.property("loadingError"), live_schools_map.property(
            "loadingError"
        )
        assert live_schools_map.setProperty("travelOriginDistrict", previous_district)

    def select_school_in_maximized_map():
        assert QMetaObject.invokeMethod(
            live_map_bridge, "selectSchoolFromWeb", Q_ARG("QVariant", school_id)
        )
        deadline = time.monotonic() + 5
        while (
            live_controller.schoolMetrics.get("straight", {}).get("state") != "ready"
            and time.monotonic() < deadline
        ):
            application.processEvents()
            time.sleep(0.025)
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
        application.processEvents()
        assert not school_details_card.property("visible")
        assert live_controller.schoolMetrics == {}

    deadline = time.monotonic() + 35
    while (
        not district_map.property("mapReady")
        and not district_map.property("loadingError")
        and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.025)
    assert district_map.property("mapReady"), district_map.property("loadingError")
    expected_district_count = len(qml_value(view_model, "districtCodes"))
    wait_for_map_count(district_map, expected_district_count)
    window.resize(1920, 1080)
    application.processEvents()
    window_content = window.contentItem()
    select_map_codes(district_webview, district_map, ("150101", "130112"))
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
    assert scrape_button_label.property("color").name() == "#fffefc"
    download_button.click()
    application.processEvents()
    confirmation_dialog = child("exportConfirmationDialog")
    assert not confirmation_dialog.property("visible")
    assert school_wizard_review_page.property("visible")
    assert_persistent_header(school_wizard_review_page)
    assert_logs_accessible(logs_button)
    assert_about_accessible()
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
        application.processEvents()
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
        application.processEvents()
        track_click = review_scrollbar.mapToItem(
            window.contentItem(),
            QPointF(review_scrollbar.width() / 2, review_scrollbar.height() - 4),
        ).toPoint()
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, track_click)
        application.processEvents()
        flickable = review_scroll.property("contentItem")
        assert flickable.property("contentY") > 0
        review_scrollbar.setProperty(
            "position", 1.0 - review_scrollbar.property("size")
        )
        application.processEvents()
        assert flickable.property("contentY") + flickable.property("height") >= (
            flickable.property("contentHeight") - 1
        )
    view_model.setThemeMode("system")
    review_summary.setProperty("text", original_summary)
    application.processEvents()
    assert not action_bar.property("visible")
    child("startSearchButton").click()
    application.processEvents()
    assert view_model.scrapeRunning, (
        view_model.statusText,
        view_model_errors,
        "\n".join(warning.toString() for warning in qml_warnings),
    )
    assert "Preparando" not in school_wizard_status.property("text"), (
        school_wizard_status.property("text"),
        qml_warnings,
    )
    assert scrape_runner.started_requests[0][1][0].level == ("primaria", "cetpro")
    assert [item.district_code for item in scrape_runner.started_requests[0][1]] == [
        "150101",
        "130112",
    ]
    cancel_button = child("cancelScrapeButton")
    assert not cancel_button.property("visible")
    assert school_wizard_page.property("visible")
    assert_persistent_header(school_wizard_page)
    assert_logs_accessible(logs_button)
    assert school_wizard_cancel_button.property("visible")
    assert not download_button.property("visible")
    for width in (560, 1280):
        window.resize(width, 600)
        application.processEvents()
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
    assert len(scrape_runner.started_requests) == 1
    scrape_output_path = scrape_runner.started_requests[0][0]
    assert scrape_output_path.name == "colegios_escale.xlsx"
    assert export_runner.started_requests == []

    scrape_runner.schoolsReceived.emit([school_record])
    application.processEvents()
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
    application.processEvents()
    assert school_details_card.property("visible")
    assert view_model.schoolDetails(school_id)["nombre"] == "Colegio Ejemplo"
    assert child("schoolDetailsName").property("text") == "Colegio Ejemplo"
    assert child("schoolDetailsAddress").property("text") == "Av. Principal"
    assert child("schoolDetailsSettlement").property("text") == "Localidad"
    assert child("schoolDetailsAlumnos").property("text") == "10"
    assert child("schoolDetailsSecciones").property("text") == "2"
    assert child("schoolDetailsOfferCount").property("text") == "1 oferta"
    qr_toggle = child("schoolQrToggle")
    assert not qr_toggle.property("checked")
    assert not child("schoolGoogleMapsQr").property("visible")
    qr_toggle.click()
    application.processEvents()
    for name in ("schoolGoogleMapsQr", "schoolWazeQr"):
        image = child(name)
        assert image.property("visible")
        assert image.property("source").toString().startswith("data:image/png;base64,")
        deadline = time.monotonic() + 5
        while image.property("sourceSize").width() == 0 and time.monotonic() < deadline:
            application.processEvents()
            time.sleep(0.025)
        assert image.property("sourceSize").width() > 0, (
            image.property("status"),
            [warning.toString() for warning in qml_warnings],
        )
    qr_toggle.click()
    application.processEvents()
    assert not child("schoolGoogleMapsQr").property("visible")
    assert (
        0 < school_details_card.property("height") < live_schools_map.property("height")
    )
    assert qml_value(district_map, "selectedCodes") == ["150101", "130112"]
    child("closeSchoolDetailsButton").click()
    application.processEvents()
    assert not school_details_card.property("visible")

    school_batch_sizes = []
    live_schools_map.schoolLocationsBatchSent.connect(school_batch_sizes.append)
    live_schools_map.clearSchoolLocations()
    application.processEvents()
    large_school_batch = [
        {
            "schoolId": "batch-" + str(index),
            "longitud": -81.3 if index == 0 else -68.7 if index == 1 else -77.2,
            "latitud": -18.3 if index == 0 else -0.05 if index == 1 else -12.1,
        }
        for index in range(1201)
    ]
    live_cluster_checkbox = live_schools_map.findChild(
        QObject, "liveSchoolClusterCheckBox"
    )
    live_visibility_checkbox = live_schools_map.findChild(
        QObject, "liveSchoolVisibilityCheckBox"
    )
    assert live_visibility_checkbox.property("visible")
    assert live_visibility_checkbox.property("checked")
    options_container = live_visibility_checkbox.parentItem()
    map_surface = live_schools_map.property("mapSurfaceItem")
    map_style_selector = child("liveMapStyleSelector")
    for width in (560, 1280):
        window.resize(width, 600)
        application.processEvents()
        top = options_container.mapToItem(map_surface, QPointF(0, 0)).y()
        bottom = options_container.mapToItem(
            map_surface, QPointF(0, options_container.height())
        ).y()
        style_bottom = map_style_selector.mapToItem(
            map_surface, QPointF(0, map_style_selector.height())
        ).y()
        travel_button = child("liveTravelButton")
        travel_top = travel_button.mapToItem(map_surface, QPointF(0, 0)).y()
        assert top >= style_bottom, (width, top, style_bottom)
        assert bottom <= travel_top, (width, bottom, travel_top)
        assert bottom <= map_surface.height(), (width, bottom, map_surface.height())
    assert live_cluster_checkbox.property("visible")
    assert not live_cluster_checkbox.property("checked")
    deadline = time.monotonic() + 10
    while not live_schools_map.property("mapReady") and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
    assert live_schools_map.property("mapReady"), live_schools_map.property(
        "loadingError"
    )
    live_webview = child("liveSchoolsMapWebView")
    assert QMetaObject.invokeMethod(
        live_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "try {"
            " if (schoolLayer.clustering || map.getSource('schools-live').workerOptions.geojsonVtOptions.cluster)"
            "  bridge.reportMapError('La agrupación debe iniciar desactivada');"
            "} catch (error) { bridge.reportMapError('Error al comprobar agrupación: ' + error.message); }",
        ),
    )
    QTest.qWait(250)
    assert not live_schools_map.property("loadingError"), live_schools_map.property(
        "loadingError"
    )
    live_visibility_checkbox.click()
    assert not live_visibility_checkbox.property("checked")
    assert not live_cluster_checkbox.property("enabled")
    live_schools_map.appendSchoolLocations(large_school_batch)
    batch_deadline = time.monotonic() + 10
    while not school_batch_sizes and time.monotonic() < batch_deadline:
        application.processEvents()
        time.sleep(0.01)
    assert school_batch_sizes
    assert live_cluster_checkbox.setProperty("checked", True)
    assert live_cluster_checkbox.property("checked")
    batch_deadline = time.monotonic() + 10
    while (
        sum(school_batch_sizes) < len(large_school_batch)
        and time.monotonic() < batch_deadline
    ):
        application.processEvents()
        time.sleep(0.025)
    assert sum(school_batch_sizes) == len(large_school_batch), (
        school_batch_sizes,
        qml_value(live_schools_map, "pendingSchoolBatches"),
        live_schools_map.property("mapReady"),
    )
    assert all(0 < size <= 500 for size in school_batch_sizes), school_batch_sizes
    wait_for_web_check(
        "(async () => {"
        "if (map.getLayoutProperty('school-points', 'visibility') !== 'none')"
        " bridge.reportMapError('Los colegios ocultos siguen visibles');"
        "const deadline = Date.now() + 10000;"
        "while ((await map.getSource('schools-live').getData()).features.length !== 1201) {"
        " if (Date.now() >= deadline) {"
        "  bridge.reportMapError('Se perdieron colegios mientras estaban ocultos'); break;"
        " }"
        " await new Promise(resolve => setTimeout(resolve, 50));"
        "}"
        "})()"
    )
    live_visibility_checkbox.click()
    assert live_visibility_checkbox.property("checked")
    assert live_cluster_checkbox.property("checked")
    assert live_cluster_checkbox.property("enabled")
    assert live_cluster_checkbox.setProperty("checked", False)
    assert not live_cluster_checkbox.property("checked")

    database_path = Path(sys.argv[2]).parent / "schools.sqlite3"
    scrape_runner.completed.emit(str(database_path), 1, 1, 1)
    application.processEvents()
    fit_deadline = time.monotonic() + 10
    while (
        not live_schools_map.property("schoolMapBoundsJson")
        and time.monotonic() < fit_deadline
    ):
        application.processEvents()
        time.sleep(0.025)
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
    QTest.qWait(250)
    live_controller = view_model._travel_times.results_controller
    live_straight_checkbox = live_schools_map.findChild(
        QObject, "travelStraightCheckBox"
    )
    live_road_checkbox = live_schools_map.findChild(QObject, "travelRoadCheckBox")
    assert live_straight_checkbox.property("checked")
    assert live_road_checkbox.property("checked")
    assert live_schools_map.findChild(QObject, "calculateTravelButton") is None
    live_road_checkbox.click()
    deadline = time.monotonic() + 5
    while (
        not live_controller.hasArea or live_controller.busy
    ) and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
    assert live_controller.hasArea
    QTest.qWait(250)
    assert QMetaObject.invokeMethod(
        live_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (!travelLayer.area || !map.getLayer('travel-area-fill'))"
            " bridge.reportMapError('Falta el área de alcance en resultados');"
            "map.getSource('schools-live').getData().then(data => {"
            " if (data.features.length !== 1201)"
            "  bridge.reportMapError('Se ocultaron colegios en resultados');"
            "});",
        ),
    )
    QTest.qWait(250)
    assert not live_schools_map.property("loadingError")

    if sys.version_info >= (3, 12):
        road_graph = view_model._travel_times._graph
        road_graph.path.parent.mkdir(parents=True, exist_ok=True)
        road_graph.path.touch()
        road_graph.stateChanged.emit()
        original_road_area = travel_time_adapter.road_area

        def fake_live_road_area(
            _graph, origin, minutes, _transport, _cancelled, *, cache, timings
        ):
            timings(0.1, 0.2)
            return {
                "type": "FeatureCollection",
                "features": [
                    travel_time_adapter.straight_line_area(origin, minutes * 60, 20)
                ],
            }

        travel_time_adapter.road_area = fake_live_road_area
        try:
            live_road_checkbox.click()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                application.processEvents()
                if (
                    live_controller.hasArea
                    and not live_controller.busy
                    and live_controller.timings
                ):
                    break
                time.sleep(0.025)
            assert live_controller.timings.get("calculation") == 0.2, (
                live_controller.status
            )
            QTest.qWait(250)
            assert QMetaObject.invokeMethod(
                live_webview,
                "runJavaScript",
                Q_ARG(
                    str,
                    "if (!travelLayer.area || !travelLayer.roadArea || !travelLayer.roadCircle"
                    " || !map.getLayer('travel-area-fill')"
                    " || !map.getLayer('travel-road-area-fill')"
                    " || !map.getLayer('travel-road-circle-outline'))"
                    " bridge.reportMapError('No se dibujaron ambas áreas');",
                ),
            )
            QTest.qWait(250)
            assert not live_schools_map.property("loadingError")
            set_origin_and_wait(
                live_webview, live_schools_map, live_controller, -77.1, -12.0
            )
            assert QMetaObject.invokeMethod(
                live_webview,
                "runJavaScript",
                Q_ARG(
                    str,
                    "(function() {"
                    " const origin = travelLayer.origin;"
                    " const circle = travelLayer.roadCircle.geometry.coordinates[0];"
                    " const road = travelLayer.roadArea.features[0].geometry.coordinates[0];"
                    " const distance = point => origin.distanceTo(maplibregl.LngLat.convert(point));"
                    " const circleDistances = circle.map(distance);"
                    " const radius = Math.max(...road.map(distance));"
                    " if (Math.abs(Math.max(...circleDistances) - radius) > 1"
                    " || Math.abs(Math.min(...circleDistances) - radius) > 1)"
                    " bridge.reportMapError('El círculo no corresponde al área vial');"
                    "})();",
                ),
            )
            QTest.qWait(250)
            assert not live_schools_map.property("loadingError"), (
                live_schools_map.property("loadingError")
            )
            set_origin_and_wait(
                live_webview, live_schools_map, live_controller, -77.2, -12.1
            )
            wait_for_web_check(
                "new Promise(resolve => {"
                " map.once('style.load', () => setTimeout(() => {"
                "  if (!travelLayer.roadCircle || !map.getLayer('travel-road-circle-outline')"
                "  || !map.getSource('travel-road-circle'))"
                "   bridge.reportMapError('Se perdió el círculo al cambiar el estilo');"
                "  resolve();"
                " }, 0));"
                " window.setMapStyle('topographic');"
                "})"
            )
            live_straight_checkbox.click()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                application.processEvents()
                if live_controller.hasArea and not live_controller.busy:
                    break
                time.sleep(0.025)
            assert live_controller.hasArea, live_controller.status
            QTest.qWait(250)
            assert QMetaObject.invokeMethod(
                live_webview,
                "runJavaScript",
                Q_ARG(
                    str,
                    "if (travelLayer.area !== null || !travelLayer.roadArea || !travelLayer.roadCircle)"
                    " bridge.reportMapError('No se desactivó el área lineal');",
                ),
            )
            QTest.qWait(250)
            assert not live_schools_map.property("loadingError")
            live_straight_checkbox.click()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                application.processEvents()
                if live_controller.hasArea and not live_controller.busy:
                    break
                time.sleep(0.025)
            assert live_controller.hasArea, live_controller.status
            live_road_checkbox.click()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                application.processEvents()
                if (
                    live_controller.hasArea
                    and not live_controller.busy
                    and not live_controller.timings
                ):
                    break
                time.sleep(0.025)
            QTest.qWait(250)
            assert QMetaObject.invokeMethod(
                live_webview,
                "runJavaScript",
                Q_ARG(
                    str,
                    "if (!travelLayer.area || travelLayer.roadArea !== null || travelLayer.roadCircle !== null)"
                    " bridge.reportMapError('No se desactivó el área por carretera');",
                ),
            )
            QTest.qWait(250)
            assert not live_schools_map.property("loadingError")
            live_straight_checkbox.click()
            QTest.qWait(250)
            assert not live_controller.hasArea
            assert QMetaObject.invokeMethod(
                live_webview,
                "runJavaScript",
                Q_ARG(
                    str,
                    "if (travelLayer.area !== null || travelLayer.roadArea !== null || travelLayer.roadCircle !== null)"
                    " bridge.reportMapError('No se desactivaron ambas áreas');",
                ),
            )
            QTest.qWait(250)
            assert not live_schools_map.property("loadingError")
            live_straight_checkbox.click()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                application.processEvents()
                if live_controller.hasArea and not live_controller.busy:
                    break
                time.sleep(0.025)
            assert live_controller.hasArea, live_controller.status
        finally:
            travel_time_adapter.road_area = original_road_area
            road_graph.path.unlink()
            road_graph.stateChanged.emit()

    live_cluster_checkbox = live_schools_map.findChild(
        QObject, "liveSchoolClusterCheckBox"
    )
    assert live_cluster_checkbox.property("visible")
    assert not live_cluster_checkbox.property("checked")
    assert QMetaObject.invokeMethod(
        live_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (schoolLayer.clustering || map.queryRenderedFeatures({layers: ['school-clusters']}).length"
            " || map.queryRenderedFeatures({layers: ['school-points']}).length < 1000)"
            " bridge.reportMapError('Los colegios deben aparecer desagrupados por defecto');",
        ),
    )
    QTest.qWait(250)
    assert not live_schools_map.property("loadingError")
    live_cluster_checkbox.click()
    assert live_cluster_checkbox.property("checked")
    QTest.qWait(1500)
    assert QMetaObject.invokeMethod(
        live_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (!schoolLayer.clustering || !map.queryRenderedFeatures({layers: ['school-clusters']})"
            ".some(f => f.properties.point_count >= 1000) || !travelLayer.area)"
            " bridge.reportMapError('No se agruparon los colegios');"
            "map.getSource('schools-live').getData().then(data => {"
            " if (data.features.length !== 1201)"
            " bridge.reportMapError('Se perdieron colegios al agrupar');"
            "});",
        ),
    )
    QTest.qWait(250)
    assert not live_schools_map.property("loadingError"), live_schools_map.property(
        "loadingError"
    )
    live_visibility_checkbox.click()
    assert not live_visibility_checkbox.property("checked")
    assert live_cluster_checkbox.property("checked")
    assert not live_cluster_checkbox.property("enabled")
    assert live_controller.hasArea
    wait_for_web_check(
        "new Promise(resolve => {"
        " map.once('style.load', () => setTimeout(async () => {"
        "  for (const id of ['school-clusters', 'school-cluster-count',"
        "  'school-points', 'school-level-icons']) {"
        "   if (map.getLayoutProperty(id, 'visibility') !== 'none')"
        "    bridge.reportMapError('Una capa de colegios no está oculta: ' + id);"
        "  }"
        "  if (!travelLayer.area) bridge.reportMapError('Se perdió el área de alcance');"
        "  const deadline = Date.now() + 10000;"
        "  while ((await map.getSource('schools-live').getData()).features.length !== 1201) {"
        "   if (Date.now() >= deadline) {"
        "    bridge.reportMapError('Se perdieron colegios ocultos'); break;"
        "   }"
        "   await new Promise(done => setTimeout(done, 50));"
        "  }"
        "  resolve();"
        " }, 0));"
        " window.setMapStyle('satellite');"
        "})"
    )
    live_visibility_checkbox.click()
    assert live_visibility_checkbox.property("checked")
    assert live_cluster_checkbox.property("checked")
    assert live_cluster_checkbox.property("enabled")
    QTest.qWait(500)
    assert QMetaObject.invokeMethod(
        live_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (!schoolLayer.clustering || map.getLayoutProperty('school-clusters', 'visibility') !== 'visible')"
            " bridge.reportMapError('No se restauraron los colegios agrupados');",
        ),
    )
    QTest.qWait(250)
    assert not live_schools_map.property("loadingError")
    live_cluster_checkbox.click()
    assert not live_cluster_checkbox.property("checked")
    QTest.qWait(1500)
    assert QMetaObject.invokeMethod(
        live_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (schoolLayer.clustering || map.queryRenderedFeatures({layers: ['school-clusters']}).length"
            " || map.queryRenderedFeatures({layers: ['school-points']}).length < 1000)"
            " bridge.reportMapError('No se restauraron los puntos individuales');",
        ),
    )
    QTest.qWait(250)
    assert not live_schools_map.property("loadingError")

    set_origin_and_wait(live_webview, live_schools_map, live_controller, -75, -12.1)
    set_origin_and_wait(live_webview, live_schools_map, live_controller, -77.2, -12.1)
    assert_map_maximizes(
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
    application.processEvents()
    metrics_label = school_details_card.findChild(QObject, "schoolTravelMetricsValue")
    live_road_checkbox.click()
    deadline = time.monotonic() + 5
    while (
        live_controller.schoolMetrics.get("straight", {}).get("state") != "ready"
        or live_controller.schoolMetrics.get("road", {}).get("state") != "error"
    ) and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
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
            deadline = time.monotonic() + 5
            while (
                live_controller.schoolMetrics.get("road", {}).get("state") != "ready"
                and time.monotonic() < deadline
            ):
                application.processEvents()
                time.sleep(0.025)
            assert "Por carretera: 17.5 km · 20 min" in metrics_label.property("text")
            live_straight_checkbox.click()
            deadline = time.monotonic() + 5
            while (
                live_controller.schoolMetrics.get("road", {}).get("state") != "ready"
                and time.monotonic() < deadline
            ):
                application.processEvents()
                time.sleep(0.025)
            assert "Línea recta:" not in metrics_label.property("text")
            assert "Por carretera:" in metrics_label.property("text")
            live_road_checkbox.click()
            application.processEvents()
            assert "Selecciona al menos un área" in metrics_label.property("text")
            live_straight_checkbox.click()
            deadline = time.monotonic() + 5
            while (
                live_controller.schoolMetrics.get("straight", {}).get("state")
                != "ready"
                and time.monotonic() < deadline
            ):
                application.processEvents()
                time.sleep(0.025)
            assert "Línea recta:" in metrics_label.property("text")
            assert "Por carretera:" not in metrics_label.property("text")
        finally:
            travel_time_adapter.road_metrics = original_road_metrics
            travel_time_adapter.road_area = original_road_area
            road_graph.path.unlink()
            road_graph.stateChanged.emit()
    child("closeSchoolDetailsButton").click()
    application.processEvents()
    live_controller.invalidate()
    live_schools_map.clearSchoolLocations()
    application.processEvents()
    assert school_wizard_page.property("visible")
    assert_persistent_header(school_wizard_page)
    assert_logs_accessible(logs_button)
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
    application.processEvents()
    assert not school_wizard_page.property("visible")
    assert view_model.property("exportsAvailable")
    assert window.findChild(QObject, "downloadExcelButton") is None
    assert window.findChild(QObject, "downloadPdfButton") is None
    assert window.findChild(QObject, "downloadEduEscaleButton") is None

    for kind, suffix in (("excel", ".xlsx"), ("pdf", ".pdf")):
        selected_path = default_export_path.parent / ("maps" + suffix)
        window.setProperty("pendingAction", kind)
        window.setProperty(
            "pendingOutputUrl", QUrl.fromLocalFile(str(selected_path)).toString()
        )
        assert QMetaObject.invokeMethod(window, "openPendingConfirmation")
        application.processEvents()
        maps_checkbox = child("googleMapsCheckBox")
        assert maps_checkbox.property("visible")
        assert not maps_checkbox.property("checked")
        maps_checkbox.setProperty("checked", True)
        child("confirmActionButton").click()
        application.processEvents()
        assert export_runner.started_requests[-1] == (
            kind,
            database_path,
            selected_path,
            True,
        )
        view_model._exports.running = False
        view_model.stateChanged.emit()

    window.setProperty("pendingAction", "eduescale")
    window.setProperty(
        "pendingOutputUrl", QUrl.fromLocalFile(str(default_export_path)).toString()
    )
    assert QMetaObject.invokeMethod(window, "openPendingConfirmation")
    application.processEvents()
    assert not child("googleMapsCheckBox").property("visible")
    assert not child("googleMapsCheckBox").property("checked")
    child("cancelConfirmationButton").click()
    application.processEvents()
    export_runner.started_requests.clear()

    options_dialog = child("eduEscaleOptionsDialog")
    protected_path = default_export_path.parent / "protegido.eduescale"
    options_dialog.setProperty(
        "outputUrl", QUrl.fromLocalFile(str(protected_path)).toString()
    )
    assert QMetaObject.invokeMethod(options_dialog, "open")
    application.processEvents()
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
    application.processEvents()
    assert not options_dialog.property("visible")
    assert password.property("text") == ""
    assert confirmation.property("text") == ""
    assert child("exportConfirmationDialog").property("visible")
    child("confirmActionButton").click()
    application.processEvents()
    assert export_runner.started_requests[-1] == (
        "eduescale",
        database_path,
        protected_path,
        "clave-prueba",
        False,
    )
    assert window.property("pendingEduEscalePassword") == ""
    view_model._exports.running = False
    view_model.stateChanged.emit()
    export_runner.started_requests.clear()

    compressed_path = default_export_path.parent / "comprimido.eduescale"
    options_dialog.setProperty(
        "outputUrl", QUrl.fromLocalFile(str(compressed_path)).toString()
    )
    assert QMetaObject.invokeMethod(options_dialog, "open")
    application.processEvents()
    child("protectEduEscaleCheckBox").setProperty("checked", False)
    child("compressEduEscaleCheckBox").setProperty("checked", True)
    child("confirmEduEscaleOptionsButton").click()
    application.processEvents()
    child("confirmActionButton").click()
    application.processEvents()
    assert export_runner.started_requests[-1] == (
        "eduescale",
        database_path,
        compressed_path,
        None,
        True,
    )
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
    application.processEvents()
    assert filter_sets.property("count") >= 20
    assert show_all_saved_searches_button.property("enabled")
    show_all_saved_searches_button.click()
    all_searches_dialog = child("allSavedSearchesDialog")
    all_searches_list = child("allSavedSearchesListView")
    all_searches_scrollbar = child("allSavedSearchesScrollBar")
    application.processEvents()
    assert all_searches_dialog.property("visible")
    assert all_searches_list.property("count") == filter_sets.property("count")
    assert all_searches_list.property("contentHeight") > all_searches_list.property(
        "height"
    )
    assert all_searches_scrollbar.property("visible")
    child("closeAllSavedSearchesDialogButton").click()
    application.processEvents()
    assert not all_searches_dialog.property("visible")
    assert search_list_view.property("contentHeight") > search_list_view.property(
        "height"
    )
    for _ in range(20):
        search_list_view.setProperty(
            "contentY", search_list_view.property("contentHeight")
        )
        application.processEvents()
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
    application.processEvents()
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
    application.processEvents()
    assert view_model.darkTheme is True
    assert view_model.themeMode == "dark"
    assert theme_selector.property("currentText") == "Oscuro"
    assert window.property("canvasColor") != light_canvas
    assert settings.value("appearance/themeMode") == "dark"

    assert QMetaObject.invokeMethod(theme_selector, "activated", Q_ARG(int, 1))
    application.processEvents()
    assert view_model.darkTheme is False
    assert theme_selector.property("currentText") == "Claro"
    assert view_model.themeMode == "light"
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
    application.processEvents()
    assert filter_sets.property("count") == 0
    assert not clear_saved_searches_button.property("enabled")
    assert not show_all_saved_searches_button.property("enabled")
    assert qml_value(window, "selectedDistrictCodes") == districts_before_search_clear
    assert {
        name: child(name).property("checked") for name in criteria_before_search_clear
    } == criteria_before_search_clear


if __name__ == "__main__":
    try:
        run()
    finally:
        view_model.shutdown()
