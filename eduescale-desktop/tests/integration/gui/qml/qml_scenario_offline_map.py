import json
import sqlite3
import sys
import threading
from contextlib import closing
from pathlib import Path

from PySide6.QtCore import (
    Q_ARG,
    QMetaObject,
    QObject,
    QPoint,
    QPointF,
    Qt,
    QUrl,
)

from eduescale.application.schools.school_map import SchoolMapAccumulator
from eduescale.gui.adapters import travel_jobs as travel_time_adapter
from eduescale.infrastructure.persistence import local_database

from .qml_smoke_common import (
    assert_map_maximizes,
    child,
    disable_map_travel_suggestions,
    district_map,
    live_schools_map,
    open_travel_settings,
    qml_value,
    qml_warnings,
    school_cluster_checkbox,
    school_record,
    select_map_codes,
    set_origin_and_wait,
    view_model,
    view_model_errors,
    wait_for_frame,
    wait_for_map_count,
    wait_for_object,
    wait_for_web_check,
    wait_for_web_condition,
    window,
)


def run(qtbot):
    disable_map_travel_suggestions(district_map)
    disable_map_travel_suggestions(live_schools_map)

    def wait_for_travel_control(name, root=district_map):
        return wait_for_object(qtbot, root, name)

    def wait_for_offline_condition(condition, message):
        wait_for_web_condition(
            qtbot, district_webview, district_map, condition, message
        )

    def open_travel_panel_in_maximized_map():
        qtbot.waitUntil(
            lambda: school_id in view_model._offline_map._details, timeout=10000
        )
        assert QMetaObject.invokeMethod(
            district_map.findChild(QObject, "mapBridge"),
            "selectSchoolFromWeb",
            Q_ARG("QVariant", school_id),
        )
        offline_card = child("offlineSchoolDetailsCard")
        qtbot.waitUntil(lambda: offline_card.property("visible"))
        assert (
            offline_card.parentItem().parentItem().parentItem()
            == district_map.property("mapSurfaceItem")
        )
        offline_card.findChild(QObject, "closeSchoolDetailsButton").click()
        qtbot.waitUntil(lambda: not offline_card.property("visible"))
        open_travel_settings(district_map)
        wait_for_travel_control("travelMinutes")
        wait_for_frame(qtbot)
        assert district_map.findChild(QObject, "calculateTravelButton") is None

    qtbot.waitUntil(
        lambda: bool(
            district_map.property("mapReady") or district_map.property("loadingError")
        ),
        timeout=35000,
    )
    assert district_map.property("mapReady"), district_map.property("loadingError")
    wait_for_map_count(qtbot, district_map, len(qml_value(view_model, "districtCodes")))

    view_model.setDataSource("offline")
    qtbot.waitUntil(lambda: view_model.dataSource == "offline")
    school_id = SchoolMapAccumulator().add_batch([school_record])[0]["schoolId"]
    offline_map_path = Path(sys.argv[2]).parent / "offline-map.sqlite3"
    with closing(sqlite3.connect(offline_map_path)) as database:
        database.execute(
            "CREATE TABLE records (region TEXT, province TEXT, district TEXT, payload TEXT)"
        )
        for record in (
            {**school_record, "gestion_dependencia": "A1"},
            {**school_record, "nivel": "secundaria", "gestion_dependencia": "A4"},
            {
                **school_record,
                "codigo_local": "lejos",
                "nombre": "Colegio cercano",
                "latitud": -12.11,
                "longitud": -77.21,
            },
            {**school_record, "codigo_local": "sin-coordenadas", "latitud": None},
        ):
            database.execute(
                "INSERT INTO records VALUES (?, ?, ?, ?)",
                ("Lima", "Lima", "Lima", json.dumps(record)),
            )
        database.commit()
    original_batch_size = local_database.SEARCH_BATCH_SIZE
    local_database.SEARCH_BATCH_SIZE = 1
    assert view_model.selectOfflineDatabase(
        QUrl.fromLocalFile(str(offline_map_path)).toString()
    )
    summary_dialog = child("offlineDatabaseSummaryDialog")
    assert QMetaObject.invokeMethod(summary_dialog, "open")
    qtbot.waitUntil(lambda: summary_dialog.property("visible"))
    assert child("offlineDatabaseLocationList").property("count") == 1
    child("closeOfflineDatabaseSummaryButton").click()
    qtbot.waitUntil(lambda: not summary_dialog.property("visible"))
    offline_layers = district_map.property("layerManager")
    assert offline_layers is not None
    legend = district_map.findChild(QObject, "travelBandsLegend")
    assert not district_map.property("travelHasOrigin")
    bands_state = district_map.property("travelBandsCheckBox")
    bands_state.setProperty("checked", True)
    assert not legend.property("visible")
    bands_state.setProperty("checked", False)
    offline_map_checkbox = child("mapControlLayersSection")
    assert offline_map_checkbox.property("visible")
    assert offline_layers.property("schoolsVisible")
    districts_layer = next(
        layer
        for layer in offline_layers._manager.layers()
        if layer.metadata.get("builtin") == "districts"
    )
    child("mapControlLayersSection").setProperty("expanded", True)
    offline_layers.select(districts_layer.id)
    qtbot.waitUntil(
        lambda: child("mapLayerStylesPanel").property("only") == "districts",
        timeout=5000,
    )
    assert child("mapLayerStylesPanel").property("visible")
    schools_layer = next(
        layer
        for layer in offline_layers._manager.layers()
        if layer.metadata.get("builtin") == "schools"
    )
    offline_layers.select(schools_layer.id)
    qtbot.waitUntil(lambda: child("layerFilterField").property("count") == 4)
    assert child("layerFilterOperator").property("count") == 2
    child("mapControlLayersSection").setProperty("expanded", False)
    maximize_button = child("selectionMapMaximizeButton")
    travel_button = child("mapControlLayersSection")
    window.resize(560, 600)
    wait_for_frame(qtbot)
    map_surface = district_map.property("mapSurfaceItem")
    # El panel es desplazable: el control debe quedar alcanzable al desplazarlo.
    control_scroll = child("mapControlScroll")
    control_scroll.setProperty(
        "contentY",
        max(0, control_scroll.property("contentHeight") - control_scroll.height()),
    )
    wait_for_frame(qtbot)
    assert offline_map_checkbox.mapToItem(map_surface, QPointF(0, 0)).y() >= 0
    assert (
        offline_map_checkbox.mapToItem(
            map_surface, QPointF(0, offline_map_checkbox.height())
        ).y()
        <= map_surface.height()
    )
    maximize_top_left = maximize_button.mapToItem(map_surface, QPointF(0, 0))
    assert maximize_top_left.y() >= 0
    assert maximize_top_left.y() + maximize_button.height() <= map_surface.height()
    assert maximize_top_left.x() + maximize_button.width() <= map_surface.width()
    assert travel_button.property("visible")
    control_panel = child("mapControlPanel")
    assert control_panel.property("visible")
    child("mapControlPanelToggle").click()
    qtbot.waitUntil(lambda: not control_panel.property("visible"))
    child("mapControlPanelToggle").click()
    qtbot.waitUntil(lambda: control_panel.property("visible"))
    assert travel_button.mapToItem(map_surface, QPointF(0, 0)).y() >= 0
    assert district_map.property("height") >= 250
    window.resize(1280, 720)
    wait_for_frame(qtbot)
    qtbot.waitUntil(
        lambda: district_map.property("schoolPointCount") == 2, timeout=10000
    )
    assert district_map.property("schoolPointCount") == 2, view_model_errors
    assert district_map.property("schoolOverlay")
    district_webview = child("districtMapWebView")
    wait_for_web_check(
        qtbot,
        district_webview,
        district_map,
        "window.mapTestScripts.checkOfflineLayers()",
    )
    wait_for_web_check(
        qtbot,
        district_webview,
        district_map,
        f"window.mapTestScripts.checkOfflineClassification({json.dumps(school_id)})",
    )
    local_database.SEARCH_BATCH_SIZE = original_batch_size
    assert district_map.property("schoolPointCount") == 2
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            f"window.mapTestScripts.positionOfflineSchool({json.dumps(school_id)})",
        ),
    )
    wait_for_web_check(
        qtbot,
        district_webview,
        district_map,
        "window.mapTestScripts.waitForSchoolAndBoundary()",
    )
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "window.mapTestScripts.clickOfflineSchool()",
        ),
    )
    qtbot.waitUntil(
        lambda: bool(qml_value(window, "selectedOfflineSchoolDetails").get("schoolId")),
        timeout=5000,
    )
    offline_details = qml_value(window, "selectedOfflineSchoolDetails")
    assert offline_details["nombre"] == "Colegio Ejemplo"
    assert offline_details["niveles"] == ["primaria", "secundaria"]
    assert offline_details["alumnos"] == 20
    assert qml_value(district_map, "selectedCodes") == []
    offline_card = child("offlineSchoolDetailsCard")
    assert offline_card.property("visible")
    offline_name = offline_card.findChild(QObject, "schoolDetailsName")
    qtbot.waitUntil(
        lambda: offline_name.property("text") == "Colegio Ejemplo", timeout=5000
    )
    assert offline_name.property("text") == "Colegio Ejemplo", (
        offline_name.property("text"),
        qml_value(offline_card, "schoolDetails"),
        [warning.toString() for warning in qml_warnings],
    )
    qr_toggle = offline_card.findChild(QObject, "schoolQrToggle")
    assert not qr_toggle.property("checked")
    assert not offline_card.findChild(QObject, "schoolGoogleMapsQr").property("visible")
    qr_toggle.click()
    qtbot.waitUntil(
        lambda: offline_card.findChild(QObject, "schoolGoogleMapsQr").property(
            "visible"
        )
    )
    for name in ("schoolGoogleMapsQr", "schoolWazeQr"):
        qr = offline_card.findChild(QObject, name)
        assert qr is not None and qr.property("visible")
        qtbot.waitUntil(
            lambda qr=qr: qr.property("sourceSize").width() != 0,
            timeout=5000,
        )
        assert qr.property("sourceSize").width() > 0, (
            qr.property("status"),
            [warning.toString() for warning in qml_warnings],
        )
    qr_toggle.click()
    qtbot.waitUntil(
        lambda: (
            not offline_card.findChild(QObject, "schoolGoogleMapsQr").property(
                "visible"
            )
        )
    )
    view_model._offline_map_runner.viewportReceived.emit(
        [
            {**details, "alumnos": 30} if details["schoolId"] == school_id else details
            for details in view_model._offline_map._details.values()
        ],
        False,
    )
    qtbot.waitUntil(
        lambda: qml_value(window, "selectedOfflineSchoolDetails").get("alumnos") == 30
    )
    offline_card.findChild(QObject, "closeSchoolDetailsButton").click()
    qtbot.waitUntil(lambda: qml_value(window, "selectedOfflineSchoolDetails") == {})
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "window.mapTestScripts.pickOfflineSchoolOrigin()",
        ),
    )
    qtbot.waitUntil(
        lambda: bool(district_map.property("travelHasOrigin")), timeout=5000
    )
    assert district_map.property("travelOriginDistrict")
    assert qml_value(window, "selectedOfflineSchoolDetails") == {}
    assert qml_value(district_map, "selectedCodes") == []
    assert district_map.property("mapReady"), district_map.property("loadingError")
    assert QMetaObject.invokeMethod(
        district_map.findChild(QObject, "mapBridge"),
        "selectSchoolFromWeb",
        Q_ARG("QVariant", school_id),
    )
    qtbot.waitUntil(lambda: child("offlineSchoolDetailsCard").property("visible"))
    offline_controller = view_model._travel_times.offline_controller
    qtbot.waitUntil(
        lambda: offline_controller.hasArea and not offline_controller.busy,
        timeout=5000,
    )
    assert offline_controller.hasArea, offline_controller.status
    open_travel_settings(district_map)
    wait_for_travel_control("travelMinutes")
    assert district_map.findChild(QObject, "travelRoadCheckBox").property("checked")
    wait_for_offline_condition(
        "travelLayer.area && travelLayer.roadArea === null",
        "No se mostró la línea recta sin red vial",
    )
    window.resize(560, 600)
    wait_for_frame(qtbot)
    open_travel_settings(district_map)
    bands_checkbox = wait_for_travel_control("travelBandsCheckBox")
    bands_checkbox.click()
    legend = district_map.findChild(QObject, "travelBandsLegend")
    assert not legend.property("visible"), "No hay zonas viales dibujadas"
    bands_checkbox.click()
    assert not legend.property("visible")
    window.resize(1280, 720)
    wait_for_frame(qtbot)
    qtbot.waitUntil(
        lambda: (
            not (
                offline_controller.schoolMetrics.get("straight", {}).get("state")
                != "ready"
                or offline_controller.schoolMetrics.get("road", {}).get("state")
                != "error"
            )
        ),
        timeout=5000,
    )
    offline_card = next(
        card
        for card in window.findChildren(QObject, "offlineSchoolDetailsCard")
        if card.property("visible")
    )
    metrics_text = offline_card.findChild(QObject, "schoolTravelMetricsValue").property(
        "text"
    )
    assert "Línea recta:" in metrics_text and "km" in metrics_text, (
        metrics_text,
        offline_controller.schoolMetrics,
        offline_controller.schoolMetricsError,
        qml_value(window, "selectedOfflineSchoolDetails"),
    )
    assert "Por carretera:" in metrics_text
    offline_card.findChild(QObject, "closeSchoolDetailsButton").click()
    qtbot.waitUntil(lambda: offline_controller.schoolMetrics == {})
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "window.mapTestScripts.clickOfflineBoundary()",
        ),
    )
    qtbot.waitUntil(
        lambda: qml_value(district_map, "selectedCodes") == ["150103"], timeout=5000
    )
    assert qml_value(district_map, "selectedCodes") == ["150103"]
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "map.getSource('schools-live').setData("
            "{type: 'FeatureCollection', features: JSON.parse(JSON.stringify(schoolLayer.features))});",
        ),
    )
    assert QMetaObject.invokeMethod(
        district_webview, "runJavaScript", Q_ARG(str, "window.selectBoundary('150103')")
    )
    qtbot.waitUntil(
        lambda: not (qml_value(district_map, "selectedCodes")), timeout=5000
    )
    assert qml_value(district_map, "selectedCodes") == []
    selection_cluster_checkbox = school_cluster_checkbox(qtbot, district_map)
    assert not district_map.property("loadingError"), district_map.property(
        "loadingError"
    )
    assert selection_cluster_checkbox.property("visible")
    assert not selection_cluster_checkbox.property("checked")
    selection_cluster_checkbox.click()
    assert selection_cluster_checkbox.property("checked"), (
        selection_cluster_checkbox.property("enabled"),
        district_map.property("mapReady"),
        district_map.property("loadingError"),
    )
    wait_for_web_check(
        qtbot,
        district_webview,
        district_map,
        "window.mapTestScripts.clickSchoolCluster()",
    )
    assert qml_value(district_map, "selectedCodes") == []
    assert qml_value(window, "selectedOfflineSchoolDetails") == {}
    selection_cluster_checkbox.click()
    assert not selection_cluster_checkbox.property("checked")
    wait_for_offline_condition(
        "!schoolLayer.clustering",
        "No se desactivó la agrupación",
    )
    wait_for_web_check(
        qtbot,
        district_webview,
        district_map,
        "window.mapTestScripts.checkAppendDuringStyleTransition()",
    )
    select_map_codes(qtbot, district_webview, district_map, ["150101"])
    assert district_map.property("travelEnabled")
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(str, "window.setOriginBoundary('150101')"),
    )
    qtbot.waitUntil(
        lambda: bool(district_map.property("travelHasOrigin")), timeout=5000
    )
    assert district_map.property("travelHasOrigin")
    assert district_map.property("travelOriginDistrict") == "LIMA · LIMA · LIMA", (
        district_map.property("travelOriginDistrict"),
        district_map.property("travelError"),
        district_map.property("travelLatitude"),
        district_map.property("travelLongitude"),
    )
    assert "Plaza de Armas" in district_map.property("travelOriginCriterion")
    wait_for_offline_condition(
        "travelLayer.origin && polygons(currentFeatures.find(f => featureCode(f) === '150101').geometry)"
        ".some(p => insidePolygon([travelLayer.origin.lng, travelLayer.origin.lat], p))",
        "El origen no está dentro del distrito",
    )
    wait_for_travel_control("travelMinutes")
    wait_for_frame(qtbot)
    wait_for_travel_control("pickTravelDistrictButton").click()
    assert district_map.property("waitingForTravelOrigin")
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "window.mapTestScripts.pickDistrictOrigin()",
        ),
    )
    qtbot.waitUntil(
        lambda: not (district_map.property("waitingForTravelOrigin")), timeout=10000
    )
    assert district_map.property("travelOriginDistrict") == "LIMA · LIMA · LIMA"
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(str, "bridge.setTravelOriginDistrictFromWeb('')"),
    )
    qtbot.waitUntil(
        lambda: not (district_map.property("travelOriginDistrict")), timeout=5000
    )
    assert not district_map.property("travelOriginDistrict")
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "window.mapTestScripts.pickPointInsideDistrict()",
        ),
    )
    qtbot.waitUntil(
        lambda: district_map.property("travelOriginDistrict") == "LIMA · LIMA · LIMA",
        timeout=10000,
    )
    assert district_map.property("travelOriginDistrict") == "LIMA · LIMA · LIMA", (
        district_map.property("travelOriginDistrict"),
        district_map.property("travelError"),
        district_map.property("travelLatitude"),
        district_map.property("travelLongitude"),
    )
    assert qml_value(window, "mapLevel") == "district"
    assert district_map.property("renderedFeatureCount") == len(
        qml_value(view_model, "districtCodes")
    )
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(str, "travelLayer.setOrigin([-77.2, -12.1])"),
    )
    qtbot.waitUntil(
        lambda: (
            abs(district_map.property("travelLatitude") - (-12.1)) < 0.00001
            and abs(district_map.property("travelLongitude") - (-77.2)) < 0.00001
        ),
        timeout=5000,
    )
    open_travel_settings(district_map)
    wait_for_travel_control("travelMinutes")
    wait_for_frame(qtbot)
    assert district_map.findChild(QObject, "calculateTravelButton") is None
    straight_area_checkbox = district_map.findChild(QObject, "travelStraightCheckBox")
    road_area_checkbox = district_map.findChild(QObject, "travelRoadCheckBox")
    assert straight_area_checkbox.property("checked")
    assert road_area_checkbox.property("checked")
    road_graph = view_model._travel_times._graph
    road_graph._busy = True
    road_graph._set_progress(2 * 1024 * 1024, 4 * 1024 * 1024)
    road_graph._set_status("Reintentando")
    road_graph.stateChanged.emit()
    download_progress = district_map.findChild(QObject, "roadGraphDownloadProgress")
    qtbot.waitUntil(lambda: download_progress.property("visible"))
    assert "2.0 de 4.0 MiB (50%)" in download_progress.property("text")
    assert "Reintentando" in download_progress.property("text")
    road_graph._busy = False
    road_graph._set_status("")
    road_area_checkbox.click()
    controller = view_model._travel_times.offline_controller
    qtbot.waitUntil(lambda: controller.hasArea and not controller.busy, timeout=5000)
    assert controller.hasArea, (
        controller.status,
        controller.busy,
        district_map.property("travelHasOrigin"),
        [warning.toString() for warning in qml_warnings],
    )
    if sys.version_info >= (3, 12):
        road_graph = view_model._travel_times._graph
        road_graph.path.parent.mkdir(parents=True, exist_ok=True)
        diagnostics = district_map.findChild(QObject, "travelTimingDiagnostics")
        original_road_area = travel_time_adapter.road_area
        road_requests = []

        def fake_road_area(
            _graph,
            origin,
            minutes,
            transport,
            _cancelled,
            *,
            cache,
            timings,
            bands=False,
        ):
            road_requests.append((origin, minutes, transport))
            if origin == (-12.4, -77.4):
                raise ValueError("No se encontró una ruta de prueba")
            timings(0.25, 1.5)
            if bands:
                features = []
                for band in (4, 3, 2, 1):
                    feature = travel_time_adapter.straight_line_area(
                        origin, minutes * 60 * band / 4, 40
                    )
                    feature["properties"]["travelBand"] = band
                    features.append(feature)
                return {"type": "FeatureCollection", "features": features}
            return {
                "type": "FeatureCollection",
                "features": [
                    travel_time_adapter.straight_line_area(origin, minutes * 60, 40)
                ],
            }

        travel_time_adapter.road_area = fake_road_area
        try:
            previous_request = controller._request_id
            road_area_checkbox.click()
            qtbot.waitUntil(
                lambda: (
                    controller._request_id > previous_request
                    and controller.hasArea
                    and not controller.busy
                ),
                timeout=10000,
            )
            road_graph.path.touch()
            road_graph.stateChanged.emit()
            qtbot.waitUntil(
                lambda: controller.hasArea and not controller.busy, timeout=10000
            )
            assert controller.hasArea, controller.status
            assert controller.timings["preparation"] == 0.25
            assert controller.timings["calculation"] == 1.5
            qtbot.waitUntil(
                lambda: not ("rendering" not in controller.timings), timeout=10000
            )
            assert controller.timings.get("rendering", -1) >= 0, controller.timings
            assert diagnostics.property("visible")
            assert "preparación del motor 0.25 s" in diagnostics.property("text")
            assert "cálculo del área 1.50 s" in diagnostics.property("text")
            assert "dibujo Pendiente" not in diagnostics.property("text")
            wait_for_offline_condition(
                "travelLayer.area && travelLayer.roadArea && travelLayer.roadCircle"
                " && map.getLayer('travel-road-area-fill')"
                " && map.getLayer('travel-road-circle-outline')",
                "Faltan áreas de alcance",
            )
            bands_checkbox = district_map.findChild(QObject, "travelBandsCheckBox")
            legend = district_map.findChild(QObject, "travelBandsLegend")
            assert not bands_checkbox.property("checked")
            assert not legend.property("visible")
            bands_checkbox.click()
            assert not legend.property("visible")
            qtbot.waitUntil(
                lambda: legend.property("visible") and not controller.busy,
                timeout=10000,
            )
            reach_layer = next(
                layer
                for layer in offline_layers._manager.layers()
                if layer.metadata.get("builtin") == "reach"
            )
            reach_group = offline_layers._manager.parent_of(reach_layer.id)
            for node_id in (reach_layer.id, reach_group.id):
                offline_layers.setVisible(node_id, False)
                assert not legend.property("visible")
                offline_layers.setVisible(node_id, True)
                assert legend.property("visible")
            offline_layers.setOpacity(reach_layer.id, 0)
            assert not legend.property("visible")
            offline_layers.setOpacity(reach_layer.id, 1)
            assert legend.property("visible")
            wait_for_offline_condition(
                "travelLayer.roadArea && travelLayer.roadArea.features.length === 4"
                " && travelLayer.roadRadius && !travelLayer.roadCircle"
                " && map.getLayer('travel-road-radius-outline')",
                "No se mostraron las zonas por tiempo y el radio de 5 km",
            )
            previous_revision = district_map.property("travelOriginRevision")
            assert QMetaObject.invokeMethod(
                district_webview,
                "runJavaScript",
                Q_ARG(
                    str,
                    "travelLayer.setOrigin([-77.4, -12.4], 'Origen de prueba');",
                ),
            )
            qtbot.waitUntil(
                lambda: (
                    not controller.busy
                    and "No se encontró una ruta de prueba" in controller.status
                ),
                timeout=10000,
            )
            assert not district_map.property("travelBandsReady")
            assert not legend.property("visible")
            assert "No se encontró una ruta de prueba" in controller.status
            wait_for_offline_condition(
                "travelLayer.area && travelLayer.area.geometry.coordinates[0][0][0] === -77.4"
                " && !travelLayer.roadArea && !travelLayer.roadRadius",
                "Se conservaron zonas del origen anterior tras fallar la ruta",
            )
            assert QMetaObject.invokeMethod(
                district_webview,
                "runJavaScript",
                Q_ARG(
                    str,
                    "window.setTravelArea({type:'FeatureCollection',features:[]},"
                    f"null,'road',{previous_revision});",
                ),
            )
            wait_for_offline_condition(
                "travelLayer.roadArea === null",
                "Se aceptó un área atrasada del origen anterior",
            )
            set_origin_and_wait(
                qtbot, district_webview, district_map, controller, -77.2, -12.1
            )
            qtbot.waitUntil(lambda: legend.property("visible"), timeout=10000)
            minutes = district_map.findChild(QObject, "travelMinutes")
            assert minutes.setProperty("value", 61)
            qtbot.waitUntil(
                lambda: (
                    legend.property("visible")
                    and not controller.busy
                    and road_requests[-1][1] == 61
                ),
                timeout=10000,
            )

            def visual_children(item):
                for child_item in item.childItems():
                    yield child_item
                    yield from visual_children(child_item)

            legend_labels = {
                item.property("text")
                for item in visual_children(legend)
                if item.objectName() == "travelBandLegendItem"
            }
            assert legend_labels == {
                "Hasta 15.25 min",
                "Hasta 30.5 min",
                "Hasta 45.75 min",
                "Hasta 61 min",
            }, legend_labels
            bands_checkbox.click()
            qtbot.waitUntil(
                lambda: not legend.property("visible") and not controller.busy,
                timeout=10000,
            )
            wait_for_offline_condition(
                "travelLayer.roadArea && travelLayer.roadCircle && !travelLayer.roadRadius",
                "No se restauró el área vial habitual",
            )
            assert minutes.setProperty("value", 121)
            qtbot.waitUntil(
                lambda: controller.hasArea and not controller.busy, timeout=5000
            )
            assert controller.hasArea, controller.status
            assert district_map.findChild(QObject, "travelRoadTimeWarning").property(
                "visible"
            )
            bands_checkbox.click()
            assert not legend.property("visible")
            assert district_map.findChild(QObject, "travelRoadTimeWarning").property(
                "visible"
            )
            bands_checkbox.click()
            wait_for_offline_condition(
                "travelLayer.area && travelLayer.roadArea === null && travelLayer.roadCircle === null",
                "El límite vial debe conservar solo línea recta",
            )
            assert minutes.setProperty("value", 45)
            transport = district_map.findChild(QObject, "travelTransport")
            assert transport.setProperty("currentIndex", 1)
            qtbot.waitUntil(
                lambda: (
                    not (
                        not road_requests
                        or road_requests[-1] != ((-12.1, -77.2), 45, "pedestrian")
                    )
                ),
                timeout=10000,
            )
            assert road_requests[-1] == ((-12.1, -77.2), 45, "pedestrian")
            assert transport.setProperty("currentIndex", 0)
            assert minutes.setProperty("value", 60)
        finally:
            road_area_checkbox.click()
            travel_time_adapter.road_area = original_road_area
        qtbot.waitUntil(
            lambda: controller.hasArea and not controller.busy, timeout=5000
        )
        assert controller.hasArea, controller.status
        assert not diagnostics.property("visible")
        wait_for_offline_condition(
            "travelLayer.roadCircle === null",
            "El círculo de carretera no se borró",
        )

    original_area = travel_time_adapter.straight_line_area
    first_calculation_started = threading.Event()
    release_first_calculation = threading.Event()

    def delayed_area(*args):
        if not first_calculation_started.is_set():
            first_calculation_started.set()
            if not release_first_calculation.wait(5):
                raise TimeoutError("El cálculo de prueba no se liberó.")
        return original_area(*args)

    travel_time_adapter.straight_line_area = delayed_area
    try:
        request_before_drag = controller._request_id
        assert QMetaObject.invokeMethod(
            district_webview,
            "runJavaScript",
            Q_ARG(
                str,
                "travelLayer.setOrigin([-73.2, -3.7]);",
            ),
        )
        qtbot.waitUntil(lambda: bool(first_calculation_started.is_set()), timeout=5000)
        assert first_calculation_started.is_set()
        assert controller.busy
        travel_progress = district_map.findChild(QObject, "travelProgress")
        assert travel_progress.property("visible")
        assert travel_progress.property("indeterminate")
        first_request = controller._request_id
        assert first_request > request_before_drag
        assert QMetaObject.invokeMethod(
            district_webview,
            "runJavaScript",
            Q_ARG(
                str,
                "travelLayer.setOrigin([-77.2, -12.1]);",
            ),
        )
        qtbot.waitUntil(lambda: controller._request_id != first_request, timeout=5000)
        assert controller._request_id > first_request
        release_first_calculation.set()
        qtbot.waitUntil(
            lambda: controller.hasArea and not controller.busy, timeout=5000
        )
        assert controller.hasArea, controller.status
    finally:
        release_first_calculation.set()
        travel_time_adapter.straight_line_area = original_area

    calculations = []

    def count_area(origin, seconds, speed):
        calculations.append((origin, seconds, speed))
        return original_area(origin, seconds, speed)

    travel_time_adapter.straight_line_area = count_area
    try:
        assert QMetaObject.invokeMethod(
            district_webview,
            "runJavaScript",
            Q_ARG(
                str,
                "travelLayer.setOrigin([-73.2, -3.7]);"
                "travelLayer.setOrigin([-77.2, -12.1]);",
            ),
        )
        qtbot.waitUntil(
            lambda: bool(calculations) and controller.hasArea and not controller.busy,
            timeout=5000,
        )
        assert controller.hasArea
        assert calculations == [((-12.1, -77.2), 3600, 40)]

        previous_request = controller._request_id
        assert QMetaObject.invokeMethod(
            district_webview,
            "runJavaScript",
            Q_ARG(
                str,
                "travelLayer.setOrigin([-77.21, -12.11]);",
            ),
        )
        qtbot.waitUntil(
            lambda: controller._request_id != previous_request, timeout=5000
        )
        assert controller._request_id > previous_request
        minutes = district_map.findChild(QObject, "travelMinutes")
        assert minutes.setProperty("value", 61)
        qtbot.waitUntil(
            lambda: (
                not (
                    not calculations or calculations[-1] != ((-12.11, -77.21), 3660, 40)
                )
            ),
            timeout=5000,
        )
        assert calculations == [
            ((-12.1, -77.2), 3600, 40),
            ((-12.11, -77.21), 3660, 40),
        ]
        speed = district_map.findChild(QObject, "travelSpeed")
        assert speed.setProperty("value", 30)
        qtbot.waitUntil(
            lambda: calculations[-1] == ((-12.11, -77.21), 3660, 30), timeout=5000
        )
        assert calculations[-1] == ((-12.11, -77.21), 3660, 30)
        transport = district_map.findChild(QObject, "travelTransport")
        assert transport.setProperty("currentIndex", 1)
        qtbot.waitUntil(
            lambda: calculations[-1] == ((-12.11, -77.21), 3660, 5), timeout=5000
        )
        assert calculations[-1] == ((-12.11, -77.21), 3660, 5)
        assert transport.setProperty("currentIndex", 0)
        assert minutes.setProperty("value", 60)
        qtbot.waitUntil(
            lambda: controller.hasArea and not controller.busy, timeout=5000
        )
        assert controller.hasArea, controller.status
    finally:
        travel_time_adapter.straight_line_area = original_area

    set_origin_and_wait(qtbot, district_webview, district_map, controller, -73.2, -3.7)
    set_origin_and_wait(qtbot, district_webview, district_map, controller, -77.2, -12.1)
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str, "window.restoreMapCamera({longitude: -77.2, latitude: -12.1, zoom: 9})"
        ),
    )
    qtbot.waitUntil(
        lambda: school_id in view_model._offline_map._details, timeout=10000
    )
    assert_map_maximizes(
        qtbot,
        district_map,
        district_webview,
        "selectionMapMaximizeButton",
        open_travel_panel_in_maximized_map,
        use_escape=True,
    )
    window.resize(560, 600)
    wait_for_frame(qtbot)
    assert_map_maximizes(
        qtbot, district_map, district_webview, "selectionMapMaximizeButton"
    )
    window.resize(1280, 720)
    wait_for_frame(qtbot)
    assert controller.hasArea
    wait_for_web_check(
        qtbot,
        district_webview,
        district_map,
        "window.mapTestScripts.checkTravelArea()",
    )
    wait_for_web_check(
        qtbot,
        district_webview,
        district_map,
        "window.mapTestScripts.checkOfflineStyleChange()",
    )
    selection_cluster_checkbox.click()
    assert selection_cluster_checkbox.property("checked")
    controller.invalidate()
    wait_for_offline_condition(
        "travelLayer.area === null",
        "No se borró el área invalidada",
    )
    assert QMetaObject.invokeMethod(district_map, "scheduleTravel")
    qtbot.waitUntil(lambda: controller.hasArea and not controller.busy, timeout=5000)
    assert controller.hasArea, controller.status
    assert QMetaObject.invokeMethod(
        district_map.findChild(QObject, "mapBridge"),
        "selectSchoolFromWeb",
        Q_ARG("QVariant", school_id),
    )
    qtbot.waitUntil(lambda: child("offlineSchoolDetailsCard").property("visible"))
    offline_layers.setSchoolsVisible(False)
    qtbot.waitUntil(lambda: not offline_layers.property("schoolsVisible"))
    assert not district_map.property("schoolOverlay")
    assert district_map.property("schoolPointCount") == 0
    assert district_map.property("travelEnabled")
    assert district_map.property("travelHasOrigin")
    assert controller.hasArea
    wait_for_offline_condition(
        "map.getLayoutProperty('school-points', 'visibility') === 'none' && travelLayer.area",
        "Los colegios offline siguen visibles o se quitó el área",
    )
    assert qml_value(district_map, "selectedCodes") == ["150101"]
    assert qml_value(window, "selectedOfflineSchoolDetails") == {}

    road_graph = view_model._travel_times._graph
    road_graph.path.unlink(missing_ok=True)
    road_graph.stateChanged.emit()
    assert district_map.setProperty("autoSuggestTravelDistricts", True)
    assert QMetaObject.invokeMethod(district_map, "scheduleTravelDistrictSuggestions")
    suggestions_dialog = child("travelDistrictSuggestionsDialog")
    qtbot.waitUntil(
        lambda: bool(window.property("travelSuggestionsAlert")), timeout=20000
    )
    assert not suggestions_dialog.property("visible")
    assert QMetaObject.invokeMethod(window, "openTravelDistrictSuggestions")
    qtbot.waitUntil(lambda: bool(suggestions_dialog.property("visible")))
    assert suggestions_dialog.property("visible")
    suggestion_model = view_model.travelDistrictSuggestionModel
    assert suggestion_model.property("count") > 0, suggestions_dialog.property(
        "errorMessage"
    )
    assert suggestions_dialog.property(
        "selectedDistrictCount"
    ) == suggestion_model.property("count")
    qtbot.waitUntil(lambda: not (controller.districtMetricsBusy), timeout=10000)
    wait_for_frame(qtbot)
    assert not controller.districtMetricsBusy
    metrics = controller.districtMetrics
    assert len(metrics) == suggestion_model.property("count")
    first_metrics = next(iter(metrics.values()))
    assert first_metrics["straight"]["state"] == "ready"
    assert first_metrics["road"]["state"] == "error"
    dialog_header = child("travelDistrictSuggestionsDialogDragHeader")
    original_dialog_position = (
        suggestions_dialog.property("x"),
        suggestions_dialog.property("y"),
    )
    header_center = dialog_header.mapToItem(
        window.contentItem(),
        QPointF(dialog_header.width() / 2, dialog_header.height() / 2),
    )
    drag_start = QPoint(round(header_center.x()), round(header_center.y()))
    drag_end = drag_start + QPoint(40, 30)
    qtbot.mousePress(
        window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, drag_start
    )
    qtbot.mouseMove(window, drag_end, 100)
    qtbot.mouseRelease(
        window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, drag_end
    )
    qtbot.waitUntil(
        lambda: (
            suggestions_dialog.property("x") > original_dialog_position[0]
            and suggestions_dialog.property("y") > original_dialog_position[1]
        )
    )
    assert child("travelDistrictSuggestionTableHeader").property("visible")
    suggestion_list = child("travelDistrictSuggestionList")
    assert suggestion_list.property("count") == suggestion_model.property("count")
    assert suggestion_list.property("height") > 0
    expected_road_info = (
        "Descarga la red vial"
        if sys.version_info >= (3, 12)
        else "requiere Python 3.12 o superior"
    )
    assert expected_road_info in child("travelDistrictMetricsInfo").property("text")
    role_ids = {
        bytes(role_name).decode(): role_id
        for role_id, role_name in suggestion_model.roleNames().items()
    }

    def model_values(role_name):
        return [
            suggestion_model.data(suggestion_model.index(index, 0), role_ids[role_name])
            for index in range(suggestion_model.property("count"))
        ]

    original_codes = model_values("code")
    for code, distance, duration in zip(
        original_codes,
        model_values("straightDistanceSortValue"),
        model_values("straightDurationSortValue"),
        strict=True,
    ):
        assert distance == metrics[code]["straight"]["distanceKm"], (
            code,
            distance,
            metrics[code]["straight"]["distanceKm"],
            type(distance),
        )
        assert duration == metrics[code]["straight"]["seconds"], (
            code,
            duration,
            metrics[code]["straight"]["seconds"],
            type(duration),
        )

    sort_headers = (
        (
            "straightDistanceSortValue",
            "travelDistrictSortStraightDistance",
            True,
        ),
        (
            "straightDurationSortValue",
            "travelDistrictSortStraightDuration",
            True,
        ),
        ("roadDistanceSortValue", "travelDistrictSortRoadDistance", False),
        ("roadDurationSortValue", "travelDistrictSortRoadDuration", False),
    )
    for sort_role, header_name, metrics_available in sort_headers:
        original_values = model_values(sort_role)
        header = child(header_name)
        header.click()
        qtbot.waitUntil(
            lambda sort_role=sort_role: (
                qml_value(window, "travelDistrictSortKey") == sort_role
            )
        )
        assert qml_value(window, "travelDistrictSortAscending")
        if metrics_available:
            assert model_values(sort_role) == sorted(original_values)
        header.click()
        qtbot.waitUntil(lambda: not qml_value(window, "travelDistrictSortAscending"))
        if metrics_available:
            assert model_values(sort_role) == sorted(original_values, reverse=True)

    suggestions_dialog.findChild(
        QObject, "minimizeTravelDistrictSuggestionsButton"
    ).click()
    qtbot.waitUntil(lambda: not suggestions_dialog.property("visible"))
    chip = district_map.findChild(QObject, "travelDistrictSuggestionsChip")
    assert chip is not None and chip.property("visible")
    chip.forceActiveFocus()
    assert chip.property("activeFocus")
    qtbot.keyClick(window, Qt.Key_Space)
    assert suggestions_dialog.property("visible")
    assert not chip.property("visible")

    suggestions_dialog.findChild(
        QObject, "travelDistrictSuggestionDismissButton"
    ).click()
    qtbot.waitUntil(lambda: not suggestions_dialog.property("visible"))
    assert chip.property("visible")
    assert qml_value(district_map, "selectedCodes") == ["150101"]

    selected_layer = next(
        layer
        for layer in offline_layers._manager.layers()
        if layer.metadata.get("builtin") == "selectedDistricts"
    )
    child("mapControlLayersSection").setProperty("expanded", True)
    offline_layers.select(selected_layer.id)
    district_list = wait_for_object(qtbot, district_map, "selectedDistrictList")
    qtbot.waitUntil(lambda: district_list.property("count") == 1)
    assert QMetaObject.invokeMethod(
        district_map, "removeSelectedDistrict", Q_ARG("QVariant", "150101")
    )
    qtbot.waitUntil(lambda: district_list.property("count") == 0)
    assert qml_value(district_map, "selectedCodes") == []
    assert QMetaObject.invokeMethod(
        district_map, "addSelectedDistrict", Q_ARG("QVariant", "150101")
    )
    qtbot.waitUntil(lambda: district_list.property("count") == 1)
    assert qml_value(district_map, "selectedCodes") == ["150101"]
    child("mapControlLayersSection").setProperty("expanded", False)

    offline_layers.setSchoolsVisible(True)
    qtbot.waitUntil(
        lambda: district_map.property("schoolPointCount") == 2, timeout=10000
    )
    assert district_map.property("schoolPointCount") == 2, view_model_errors
    assert district_map.property("schoolOverlay")
    assert qml_value(district_map, "selectedCodes") == ["150101"]
    view_model.setDataSource("online")
    qtbot.waitUntil(lambda: district_map.property("schoolPointCount") == 0)
    assert not district_map.property("schoolOverlay")
    assert not district_map.property("schoolOverlayControl")
    assert district_map.property("travelEnabled")
    assert live_schools_map.property("travelEnabled")

    assert district_map.setProperty("travelController", None)
    open_travel_settings(district_map, "reach")
    qtbot.waitUntil(
        lambda: (
            not district_map.findChild(QObject, "downloadRoadGraphButton").property(
                "enabled"
            )
        )
    )
    suggested_codes = [
        "150807",
        "150801",
        "150802",
        "150803",
        "150804",
        "150805",
        "150806",
        "150808",
    ]
    suggestions = [
        {"code": code, "latitude": -11.1, "longitude": -77.6}
        for code in suggested_codes
    ]
    assert QMetaObject.invokeMethod(
        window,
        "showTravelDistrictSuggestions",
        Q_ARG("QVariant", suggestions),
        Q_ARG("QVariant", None),
        Q_ARG("QVariant", None),
    )
    assert QMetaObject.invokeMethod(window, "openTravelDistrictSuggestions")
    assert suggestions_dialog.property("visible")
    assert suggestions_dialog.property("selectedDistrictCount") == len(suggested_codes)
    child("travelDistrictSortStraightDistance").click()
    qtbot.waitUntil(
        lambda: (
            qml_value(window, "travelDistrictSortKey") == "straightDistanceSortValue"
        )
    )
    assert suggestions_dialog.property("selectedDistrictCount") == len(suggested_codes)
    assert QMetaObject.invokeMethod(
        child("applyTravelDistrictSuggestionsButton"), "click"
    )
    qtbot.waitUntil(
        lambda: set(qml_value(window, "selectedDistrictCodes")) == set(suggested_codes)
    )
    assert window.property("mapLevel") == "district"
    assert set(qml_value(window, "selectedDistrictCodes")) == set(suggested_codes)
    wait_for_web_check(
        qtbot,
        district_webview,
        district_map,
        "window.mapTestScripts.checkSuggestedDistrictHighlight()",
    )
