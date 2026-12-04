import json
import sqlite3
import sys
import threading
import time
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
from PySide6.QtTest import QTest
from qml_smoke_common import (
    application,
    assert_map_maximizes,
    child,
    district_map,
    live_schools_map,
    qml_value,
    qml_warnings,
    school_record,
    select_map_codes,
    set_origin_and_wait,
    view_model,
    view_model_errors,
    wait_for_map_count,
    window,
)

from eduescale.gui.adapters import travel_time as travel_time_adapter
from eduescale.gui.models.school_map import SchoolMapAccumulator


def run():
    district_map.setProperty("autoSuggestTravelDistricts", False)
    live_schools_map.setProperty("autoSuggestTravelDistricts", False)

    def open_travel_panel_in_maximized_map():
        assert QMetaObject.invokeMethod(
            district_map.findChild(QObject, "mapBridge"),
            "selectSchoolFromWeb",
            Q_ARG("QVariant", school_id),
        )
        application.processEvents()
        offline_card = child("offlineSchoolDetailsCard")
        assert offline_card.property("visible")
        assert (
            offline_card.parentItem().parentItem().parentItem()
            == district_map.property("mapSurfaceItem")
        )
        offline_card.findChild(QObject, "closeSchoolDetailsButton").click()
        application.processEvents()
        district_map.findChild(QObject, "selectionTravelButton").click()
        application.processEvents()
        popup = district_map.findChild(QObject, "travelTimePopup")
        assert popup.property("visible")
        assert popup.property("height") >= 400
        assert district_map.findChild(QObject, "calculateTravelButton") is None
        assert QMetaObject.invokeMethod(popup, "close")
        application.processEvents()

    deadline = time.monotonic() + 35
    while (
        not district_map.property("mapReady")
        and not district_map.property("loadingError")
        and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.025)
    assert district_map.property("mapReady"), district_map.property("loadingError")
    wait_for_map_count(district_map, len(qml_value(view_model, "districtCodes")))

    view_model.setDataSource("offline")
    application.processEvents()
    school_id = SchoolMapAccumulator().add_batch([school_record])[0]["schoolId"]
    offline_map_path = Path(sys.argv[2]).parent / "offline-map.sqlite3"
    with closing(sqlite3.connect(offline_map_path)) as database:
        database.execute(
            "CREATE TABLE records (region TEXT, province TEXT, district TEXT, payload TEXT)"
        )
        for record in (
            school_record,
            {**school_record, "nivel": "secundaria"},
            {
                **school_record,
                "codigo_local": "lejos",
                "nombre": "Colegio lejano",
                "latitud": -3.7,
                "longitud": -73.2,
            },
            {**school_record, "codigo_local": "sin-coordenadas", "latitud": None},
        ):
            database.execute(
                "INSERT INTO records VALUES (?, ?, ?, ?)",
                ("Lima", "Lima", "Lima", json.dumps(record)),
            )
        database.commit()
    assert view_model.selectOfflineDatabase(
        QUrl.fromLocalFile(str(offline_map_path)).toString()
    )
    summary_dialog = child("offlineDatabaseSummaryDialog")
    assert QMetaObject.invokeMethod(summary_dialog, "open")
    application.processEvents()
    assert summary_dialog.property("visible")
    assert child("offlineDatabaseLocationList").property("count") == 1
    child("closeOfflineDatabaseSummaryButton").click()
    application.processEvents()
    assert not summary_dialog.property("visible")
    offline_map_checkbox = child("offlineSchoolVisibilityCheckBox")
    assert offline_map_checkbox.property("visible")
    assert offline_map_checkbox.property("checked")
    maximize_button = child("selectionMapMaximizeButton")
    travel_button = child("selectionTravelButton")
    window.resize(560, 600)
    application.processEvents()
    map_surface = district_map.property("mapSurfaceItem")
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
    application.processEvents()
    assert not control_panel.property("visible")
    child("mapControlPanelToggle").click()
    application.processEvents()
    assert control_panel.property("visible")
    assert travel_button.mapToItem(map_surface, QPointF(0, 0)).y() >= 0
    assert district_map.property("height") >= 250
    window.resize(1280, 720)
    application.processEvents()
    deadline = time.monotonic() + 10
    while (
        district_map.property("schoolPointCount") != 2 and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.025)
    assert district_map.property("schoolPointCount") == 2, view_model_errors
    assert district_map.property("schoolOverlay")
    QTest.qWait(250)
    district_webview = child("districtMapWebView")
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (schoolLayer.features.length !== 2 || schoolLayer.clustering"
            " || map.getSource('schools-live').workerOptions.geojsonVtOptions.cluster"
            ' || map.getLayoutProperty("school-points", "visibility") !== "visible"'
            ' || map.getLayoutProperty("boundary-fill", "visibility") !== "visible")'
            ' bridge.reportMapError("La capa offline no está visible");',
        ),
    )
    QTest.qWait(500)
    assert not district_map.property("loadingError"), district_map.property(
        "loadingError"
    )
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "map.getSource('schools-live').setData({type: 'FeatureCollection',"
            " features: schoolLayer.features.map(feature => feature.id === "
            + json.dumps(school_id)
            + " ? {...feature, geometry: {type: 'Point', coordinates: [-77.03, -12.05]}}"
            " : feature)});"
            "map.jumpTo({center: [-77.03, -12.05], zoom: 9});",
        ),
    )
    QTest.qWait(500)
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "(function() {"
            " const point = map.project([-77.03, -12.05]);"
            " if (!map.queryRenderedFeatures(point, {layers: ['school-points']}).length)"
            "   bridge.reportMapError('No se dibujó el colegio para la prueba');"
            " const boundaries = map.queryRenderedFeatures(point, {layers: ['boundary-fill']});"
            " if (!boundaries.length || featureCode(boundaries[0]) !== '150101')"
            "   bridge.reportMapError('El colegio no está sobre Lima en la prueba');"
            " map.fire('click', {point: point, lngLat: map.unproject(point),"
            " originalEvent: {target: map.getCanvas()}});"
            "})();",
        ),
    )
    deadline = time.monotonic() + 5
    while (
        not qml_value(window, "selectedOfflineSchoolDetails").get("schoolId")
        and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.025)
    offline_details = qml_value(window, "selectedOfflineSchoolDetails")
    assert offline_details["nombre"] == "Colegio Ejemplo"
    assert offline_details["niveles"] == ["primaria", "secundaria"]
    assert offline_details["alumnos"] == 20
    assert qml_value(district_map, "selectedCodes") == []
    offline_card = child("offlineSchoolDetailsCard")
    assert offline_card.property("visible")
    offline_name = offline_card.findChild(QObject, "schoolDetailsName")
    deadline = time.monotonic() + 5
    while (
        offline_name.property("text") != "Colegio Ejemplo"
        and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.025)
    assert offline_name.property("text") == "Colegio Ejemplo", (
        offline_name.property("text"),
        qml_value(offline_card, "schoolDetails"),
        [warning.toString() for warning in qml_warnings],
    )
    qr_toggle = offline_card.findChild(QObject, "schoolQrToggle")
    assert not qr_toggle.property("checked")
    assert not offline_card.findChild(QObject, "schoolGoogleMapsQr").property("visible")
    qr_toggle.click()
    application.processEvents()
    for name in ("schoolGoogleMapsQr", "schoolWazeQr"):
        qr = offline_card.findChild(QObject, name)
        assert qr is not None and qr.property("visible")
        deadline = time.monotonic() + 5
        while qr.property("sourceSize").width() == 0 and time.monotonic() < deadline:
            application.processEvents()
            time.sleep(0.025)
        assert qr.property("sourceSize").width() > 0, (
            qr.property("status"),
            [warning.toString() for warning in qml_warnings],
        )
    qr_toggle.click()
    application.processEvents()
    assert not offline_card.findChild(QObject, "schoolGoogleMapsQr").property("visible")
    view_model._offline_map_runner.detailsReceived.emit(
        [{**offline_details, "alumnos": 30}]
    )
    application.processEvents()
    assert qml_value(window, "selectedOfflineSchoolDetails")["alumnos"] == 30
    offline_card.findChild(QObject, "closeSchoolDetailsButton").click()
    application.processEvents()
    assert qml_value(window, "selectedOfflineSchoolDetails") == {}
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "(function() { window.pickTravelOrigin('point');"
            "const point = map.project([-77.03, -12.05]);"
            "map.fire('click', {point: point, lngLat: map.unproject(point),"
            " originalEvent: {target: map.getCanvas()}}); })();",
        ),
    )
    deadline = time.monotonic() + 5
    while not district_map.property("travelHasOrigin") and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
    assert abs(district_map.property("travelLatitude") - (-12.05)) < 0.00001
    assert abs(district_map.property("travelLongitude") - (-77.03)) < 0.00001
    assert qml_value(window, "selectedOfflineSchoolDetails") == {}
    assert qml_value(district_map, "selectedCodes") == []
    assert district_map.property("mapReady"), district_map.property("loadingError")
    assert QMetaObject.invokeMethod(
        district_map.findChild(QObject, "mapBridge"),
        "selectSchoolFromWeb",
        Q_ARG("QVariant", school_id),
    )
    application.processEvents()
    offline_controller = view_model._travel_times.offline_controller
    deadline = time.monotonic() + 5
    while (
        not offline_controller.hasArea or offline_controller.busy
    ) and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
    assert offline_controller.hasArea, offline_controller.status
    assert district_map.findChild(QObject, "travelRoadCheckBox").property("checked")
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (!travelLayer.area || travelLayer.roadArea !== null)"
            " bridge.reportMapError('No se mostró la línea recta sin red vial');",
        ),
    )
    QTest.qWait(250)
    assert not district_map.property("loadingError")
    deadline = time.monotonic() + 5
    while (
        offline_controller.schoolMetrics.get("straight", {}).get("state") != "ready"
        or offline_controller.schoolMetrics.get("road", {}).get("state") != "error"
    ) and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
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
    application.processEvents()
    assert offline_controller.schoolMetrics == {}
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "(function() {"
            " const point = map.project([-76.9, -12.05]);"
            " const boundaries = map.queryRenderedFeatures(point, {layers: ['boundary-fill']});"
            " if (!boundaries.length || featureCode(boundaries[0]) !== '150103')"
            "   bridge.reportMapError('No se encontró el límite de Lima para la prueba');"
            " map.fire('click', {point: point, lngLat: map.unproject(point),"
            " originalEvent: {target: map.getCanvas()}});"
            "})();",
        ),
    )
    deadline = time.monotonic() + 5
    while (
        qml_value(district_map, "selectedCodes") != ["150103"]
        and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.025)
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
    deadline = time.monotonic() + 5
    while qml_value(district_map, "selectedCodes") and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
    assert qml_value(district_map, "selectedCodes") == []
    selection_cluster_checkbox = district_map.findChild(
        QObject, "selectionSchoolClusterCheckBox"
    )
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
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "map.getSource('schools-live').setData({type: 'FeatureCollection',"
            " features: schoolLayer.features.map(feature => ({...feature, geometry:"
            " {type: 'Point', coordinates: [-77.03, -12.05]}}))});",
        ),
    )
    QTest.qWait(500)
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "(function() {"
            " const point = map.project([-77.03, -12.05]);"
            " if (!map.queryRenderedFeatures(point, {layers: ['school-clusters']}).length)"
            "   bridge.reportMapError('No se dibujó el grupo para la prueba');"
            " window.clusterTestZoom = map.getZoom();"
            " map.fire('click', {point: point, lngLat: map.unproject(point),"
            " originalEvent: {target: map.getCanvas()}});"
            "})();",
        ),
    )
    QTest.qWait(500)
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (map.getZoom() <= window.clusterTestZoom)"
            " bridge.reportMapError('El clic en el grupo no amplió el mapa');"
            "map.getSource('schools-live').setData("
            "{type: 'FeatureCollection', features: JSON.parse(JSON.stringify(schoolLayer.features))});",
        ),
    )
    QTest.qWait(250)
    assert not district_map.property("loadingError"), district_map.property(
        "loadingError"
    )
    assert qml_value(district_map, "selectedCodes") == []
    assert qml_value(window, "selectedOfflineSchoolDetails") == {}
    selection_cluster_checkbox.click()
    assert not selection_cluster_checkbox.property("checked")
    QTest.qWait(500)
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "(function() {"
            " const getSource = map.getSource;"
            " const original = schoolLayer.features.map(feature => ({"
            "   schoolId: feature.id, longitud: feature.geometry.coordinates[0],"
            "   latitud: feature.geometry.coordinates[1],"
            "   gestionTipo: feature.properties.gestionTipo,"
            "   nivelGlifos: feature.properties.nivelGlifos"
            " }));"
            " map.getSource = function(id) {"
            '   return id === "schools-live" ? null : getSource.call(this, id);'
            " };"
            " try {"
            '   window.appendSchoolLocations([{schoolId: "style-transition-test",'
            "     latitud: -12, longitud: -77}]);"
            '   if (!schoolLayer.features.some(feature => feature.id === "style-transition-test"))'
            '     bridge.reportMapError("Se perdieron colegios al cambiar el estilo");'
            " } finally {"
            "   map.getSource = getSource;"
            "   window.clearSchoolLocations();"
            "   window.appendSchoolLocations(original);"
            " }"
            "})();",
        ),
    )
    QTest.qWait(250)
    assert not district_map.property("loadingError"), district_map.property(
        "loadingError"
    )
    select_map_codes(district_webview, district_map, ["150101"])
    assert district_map.property("travelEnabled")
    deadline = time.monotonic() + 5
    while not district_map.property("travelHasOrigin") and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
    assert district_map.property("travelHasOrigin")
    assert district_map.property("travelOriginDistrict") == "LIMA · LIMA · LIMA", (
        district_map.property("travelOriginDistrict"),
        district_map.property("travelError"),
        district_map.property("travelLatitude"),
        district_map.property("travelLongitude"),
    )
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (!polygons(currentFeatures.find(f => featureCode(f) === '150101').geometry)"
            ".some(p => insidePolygon([travelLayer.origin.lng,"
            " travelLayer.origin.lat], p)))"
            " bridge.reportMapError('El origen no está dentro del distrito');",
        ),
    )
    QTest.qWait(250)
    assert not district_map.property("loadingError"), district_map.property(
        "loadingError"
    )
    district_map.findChild(QObject, "selectionTravelButton").click()
    application.processEvents()
    district_map.findChild(QObject, "pickTravelDistrictButton").click()
    assert district_map.property("waitingForTravelOrigin")
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "(function() { const point = map.project(interiorPoint("
            "currentFeatures.find(f => featureCode(f) === '150101').geometry));"
            "map.fire('click', {point: point, lngLat: map.unproject(point),"
            " originalEvent: {target: map.getCanvas()}}); })();",
        ),
    )
    deadline = time.monotonic() + 10
    while (
        district_map.property("waitingForTravelOrigin") and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.025)
    assert district_map.property("travelOriginDistrict") == "LIMA · LIMA · LIMA"
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(str, "bridge.setTravelOriginDistrictFromWeb('')"),
    )
    deadline = time.monotonic() + 5
    while district_map.property("travelOriginDistrict") and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
    assert not district_map.property("travelOriginDistrict")
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "(function() { window.pickTravelOrigin('point');"
            "const point = map.project(interiorPoint("
            "currentFeatures.find(f => featureCode(f) === '150101').geometry));"
            "map.fire('click', {point: point, lngLat: map.unproject(point),"
            " originalEvent: {target: map.getCanvas()}}); })();",
        ),
    )
    deadline = time.monotonic() + 10
    while (
        district_map.property("travelOriginDistrict") != "LIMA · LIMA · LIMA"
        and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.025)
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
    QTest.qWait(250)
    district_map.findChild(QObject, "selectionTravelButton").click()
    application.processEvents()
    assert district_map.findChild(QObject, "calculateTravelButton") is None
    straight_area_checkbox = district_map.findChild(QObject, "travelStraightCheckBox")
    road_area_checkbox = district_map.findChild(QObject, "travelRoadCheckBox")
    assert straight_area_checkbox.property("checked")
    assert road_area_checkbox.property("checked")
    road_area_checkbox.click()
    controller = view_model._travel_times.offline_controller
    deadline = time.monotonic() + 5
    while (not controller.hasArea or controller.busy) and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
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
            _graph, origin, minutes, transport, _cancelled, *, cache, timings
        ):
            road_requests.append((origin, minutes, transport))
            timings(0.25, 1.5)
            return {
                "type": "FeatureCollection",
                "features": [
                    travel_time_adapter.straight_line_area(origin, minutes * 60, 40)
                ],
            }

        travel_time_adapter.road_area = fake_road_area
        try:
            road_area_checkbox.click()
            QTest.qWait(500)
            assert controller.hasArea
            road_graph.path.touch()
            road_graph.stateChanged.emit()
            deadline = time.monotonic() + 10
            while (
                not controller.hasArea or controller.busy
            ) and time.monotonic() < deadline:
                application.processEvents()
                time.sleep(0.025)
            assert controller.hasArea, controller.status
            assert controller.timings["preparation"] == 0.25
            assert controller.timings["calculation"] == 1.5
            deadline = time.monotonic() + 10
            while "rendering" not in controller.timings and time.monotonic() < deadline:
                application.processEvents()
                time.sleep(0.025)
            assert controller.timings.get("rendering", -1) >= 0, controller.timings
            assert diagnostics.property("visible")
            assert "preparación del motor 0.25 s" in diagnostics.property("text")
            assert "cálculo del área 1.50 s" in diagnostics.property("text")
            assert "dibujo Pendiente" not in diagnostics.property("text")
            QTest.qWait(250)
            assert QMetaObject.invokeMethod(
                district_webview,
                "runJavaScript",
                Q_ARG(
                    str,
                    "if (!travelLayer.area || !travelLayer.roadArea || !travelLayer.roadCircle"
                    " || !map.getLayer('travel-road-area-fill')"
                    " || !map.getLayer('travel-road-circle-outline'))"
                    " bridge.reportMapError('Faltan áreas de alcance');",
                ),
            )
            QTest.qWait(250)
            assert not district_map.property("loadingError")
            minutes = district_map.findChild(QObject, "travelMinutes")
            assert minutes.setProperty("value", 121)
            deadline = time.monotonic() + 5
            while (
                not controller.hasArea or controller.busy
            ) and time.monotonic() < deadline:
                application.processEvents()
                time.sleep(0.025)
            assert controller.hasArea, controller.status
            assert district_map.findChild(QObject, "travelRoadTimeWarning").property(
                "visible"
            )
            QTest.qWait(250)
            assert QMetaObject.invokeMethod(
                district_webview,
                "runJavaScript",
                Q_ARG(
                    str,
                    "if (!travelLayer.area || travelLayer.roadArea !== null || travelLayer.roadCircle !== null)"
                    " bridge.reportMapError('El límite vial debe conservar solo línea recta');",
                ),
            )
            QTest.qWait(250)
            assert not district_map.property("loadingError")
            assert minutes.setProperty("value", 45)
            transport = district_map.findChild(QObject, "travelTransport")
            assert transport.setProperty("currentIndex", 1)
            deadline = time.monotonic() + 10
            while (
                not road_requests
                or road_requests[-1] != ((-12.1, -77.2), 45, "pedestrian")
            ) and time.monotonic() < deadline:
                application.processEvents()
                time.sleep(0.025)
            assert road_requests[-1] == ((-12.1, -77.2), 45, "pedestrian")
            assert transport.setProperty("currentIndex", 0)
            assert minutes.setProperty("value", 60)
        finally:
            road_area_checkbox.click()
            travel_time_adapter.road_area = original_road_area
        deadline = time.monotonic() + 5
        while (
            not controller.hasArea or controller.busy
        ) and time.monotonic() < deadline:
            application.processEvents()
            time.sleep(0.025)
        assert controller.hasArea, controller.status
        assert not diagnostics.property("visible")
        QTest.qWait(250)
        assert QMetaObject.invokeMethod(
            district_webview,
            "runJavaScript",
            Q_ARG(
                str,
                "if (travelLayer.roadCircle !== null)"
                " bridge.reportMapError('El círculo de carretera no se borró');",
            ),
        )
        QTest.qWait(250)
        assert not district_map.property("loadingError")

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
        deadline = time.monotonic() + 5
        while not first_calculation_started.is_set() and time.monotonic() < deadline:
            application.processEvents()
            time.sleep(0.025)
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
        deadline = time.monotonic() + 5
        while controller._request_id == first_request and time.monotonic() < deadline:
            application.processEvents()
            time.sleep(0.025)
        assert controller._request_id > first_request
        release_first_calculation.set()
        deadline = time.monotonic() + 5
        while (
            not controller.hasArea or controller.busy
        ) and time.monotonic() < deadline:
            application.processEvents()
            time.sleep(0.025)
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
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            application.processEvents()
            if calculations and controller.hasArea and not controller.busy:
                break
            time.sleep(0.025)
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
        deadline = time.monotonic() + 5
        while (
            controller._request_id == previous_request and time.monotonic() < deadline
        ):
            application.processEvents()
            time.sleep(0.01)
        assert controller._request_id > previous_request
        minutes = district_map.findChild(QObject, "travelMinutes")
        assert minutes.setProperty("value", 61)
        deadline = time.monotonic() + 5
        while (
            not calculations or calculations[-1] != ((-12.11, -77.21), 3660, 40)
        ) and time.monotonic() < deadline:
            application.processEvents()
            time.sleep(0.025)
        assert calculations == [
            ((-12.1, -77.2), 3600, 40),
            ((-12.11, -77.21), 3660, 40),
        ]
        speed = district_map.findChild(QObject, "travelSpeed")
        assert speed.setProperty("value", 30)
        deadline = time.monotonic() + 5
        while (
            calculations[-1] != ((-12.11, -77.21), 3660, 30)
            and time.monotonic() < deadline
        ):
            application.processEvents()
            time.sleep(0.025)
        assert calculations[-1] == ((-12.11, -77.21), 3660, 30)
        transport = district_map.findChild(QObject, "travelTransport")
        assert transport.setProperty("currentIndex", 1)
        deadline = time.monotonic() + 5
        while (
            calculations[-1] != ((-12.11, -77.21), 3660, 5)
            and time.monotonic() < deadline
        ):
            application.processEvents()
            time.sleep(0.025)
        assert calculations[-1] == ((-12.11, -77.21), 3660, 5)
        assert transport.setProperty("currentIndex", 0)
        assert minutes.setProperty("value", 60)
        deadline = time.monotonic() + 5
        while (
            not controller.hasArea or controller.busy
        ) and time.monotonic() < deadline:
            application.processEvents()
            time.sleep(0.025)
        assert controller.hasArea, controller.status
    finally:
        travel_time_adapter.straight_line_area = original_area

    set_origin_and_wait(district_webview, district_map, controller, -73.2, -3.7)
    set_origin_and_wait(district_webview, district_map, controller, -77.2, -12.1)
    assert_map_maximizes(
        district_map,
        district_webview,
        "selectionMapMaximizeButton",
        open_travel_panel_in_maximized_map,
        use_escape=True,
    )
    window.resize(560, 600)
    application.processEvents()
    assert_map_maximizes(district_map, district_webview, "selectionMapMaximizeButton")
    window.resize(1280, 720)
    application.processEvents()
    assert controller.hasArea
    QTest.qWait(250)
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (!travelLayer.area || travelLayer.area.geometry.type !== 'Polygon'"
            " || !map.getLayer('travel-area-fill')"
            " || map.getPaintProperty('travel-area-fill', 'fill-color') !== '#D14333'"
            " || map.getPaintProperty('travel-area-fill', 'fill-opacity') !== 0.18"
            " || !insidePolygon([-77.2, -12.1], travelLayer.area.geometry.coordinates)"
            " || insidePolygon([-73.2, -3.7], travelLayer.area.geometry.coordinates))"
            " bridge.reportMapError('El área de alcance no es válida');"
            "map.getSource('schools-live').getData().then(data => {"
            " if (data.features.length !== 2)"
            " bridge.reportMapError('Se ocultaron colegios fuera del área: ' + data.features.length);"
            "});",
        ),
    )
    QTest.qWait(250)
    assert not district_map.property("loadingError"), district_map.property(
        "loadingError"
    )
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "window.setMapStyle('topographic');"
            "map.once('style.load', () => {"
            " if (!travelLayer.area || !map.getLayer('travel-area-fill'))"
            " bridge.reportMapError('Se perdió el área al cambiar el estilo');"
            " if (schoolLayer.clustering || map.getSource('schools-live').workerOptions.geojsonVtOptions.cluster)"
            " bridge.reportMapError('Se perdió la opción de agrupación al cambiar el estilo');"
            " map.getSource('schools-live').getData().then(data => {"
            "  if (data.features.length !== 2)"
            "   bridge.reportMapError('Se perdieron colegios al cambiar el estilo');"
            " });"
            "});",
        ),
    )
    QTest.qWait(1000)
    assert not district_map.property("loadingError"), district_map.property(
        "loadingError"
    )
    selection_cluster_checkbox.click()
    assert selection_cluster_checkbox.property("checked")
    controller.invalidate()
    QTest.qWait(250)
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (travelLayer.area !== null)"
            " bridge.reportMapError('No se borró el área invalidada');",
        ),
    )
    QTest.qWait(250)
    assert not district_map.property("loadingError"), district_map.property(
        "loadingError"
    )
    assert QMetaObject.invokeMethod(district_map, "scheduleTravel")
    deadline = time.monotonic() + 5
    while (not controller.hasArea or controller.busy) and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
    assert controller.hasArea, controller.status
    assert QMetaObject.invokeMethod(
        district_map.findChild(QObject, "mapBridge"),
        "selectSchoolFromWeb",
        Q_ARG("QVariant", school_id),
    )
    application.processEvents()
    assert child("offlineSchoolDetailsCard").property("visible")
    offline_map_checkbox.click()
    application.processEvents()
    assert not offline_map_checkbox.property("checked")
    assert not district_map.property("schoolOverlay")
    assert district_map.property("schoolPointCount") == 0
    assert district_map.property("travelEnabled")
    assert district_map.property("travelHasOrigin")
    assert controller.hasArea
    QTest.qWait(250)
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            'if (map.getLayoutProperty("school-points", "visibility") !== "none")'
            ' bridge.reportMapError("Los colegios offline siguen visibles");',
        ),
    )
    QTest.qWait(250)
    assert not district_map.property("loadingError"), district_map.property(
        "loadingError"
    )
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (!travelLayer.area) bridge.reportMapError('Se quitó el área al ocultar colegios');",
        ),
    )
    QTest.qWait(250)
    assert not district_map.property("loadingError")
    assert qml_value(district_map, "selectedCodes") == ["150101"]
    assert qml_value(window, "selectedOfflineSchoolDetails") == {}

    road_graph = view_model._travel_times._graph
    road_graph.path.unlink(missing_ok=True)
    road_graph.stateChanged.emit()
    assert district_map.setProperty("autoSuggestTravelDistricts", True)
    assert QMetaObject.invokeMethod(district_map, "scheduleTravelDistrictSuggestions")
    suggestions_dialog = child("travelDistrictSuggestionsDialog")
    deadline = time.monotonic() + 20
    while not suggestions_dialog.property("visible") and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
    assert suggestions_dialog.property("visible")
    suggestion_model = view_model.travelDistrictSuggestionModel
    assert suggestion_model.property("count") > 0, suggestions_dialog.property(
        "errorMessage"
    )
    assert suggestions_dialog.property(
        "selectedDistrictCount"
    ) == suggestion_model.property("count")
    deadline = time.monotonic() + 10
    while controller.districtMetricsBusy and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.025)
    application.processEvents()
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
    QTest.mousePress(
        window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, drag_start
    )
    QTest.mouseMove(window, drag_end, 100)
    QTest.mouseRelease(
        window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, drag_end
    )
    application.processEvents()
    assert suggestions_dialog.property("x") > original_dialog_position[0]
    assert suggestions_dialog.property("y") > original_dialog_position[1]
    assert child("travelDistrictSuggestionTableHeader").property("visible")
    suggestion_list = child("travelDistrictSuggestionList")
    assert suggestion_list.property("count") == suggestion_model.property("count")
    assert suggestion_list.property("height") > 0
    assert "Descarga la red vial" in child("travelDistrictMetricsInfo").property("text")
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
        application.processEvents()
        assert qml_value(window, "travelDistrictSortKey") == sort_role
        assert qml_value(window, "travelDistrictSortAscending")
        if metrics_available:
            assert model_values(sort_role) == sorted(original_values)
        header.click()
        application.processEvents()
        assert not qml_value(window, "travelDistrictSortAscending")
        if metrics_available:
            assert model_values(sort_role) == sorted(original_values, reverse=True)

    suggestions_dialog.findChild(
        QObject, "travelDistrictSuggestionDismissButton"
    ).click()
    QTest.qWait(250)
    assert not suggestions_dialog.property("visible")
    assert qml_value(district_map, "selectedCodes") == ["150101"]

    offline_map_checkbox.click()
    deadline = time.monotonic() + 10
    while (
        district_map.property("schoolPointCount") != 2 and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.025)
    assert district_map.property("schoolPointCount") == 2, view_model_errors
    assert district_map.property("schoolOverlay")
    assert qml_value(district_map, "selectedCodes") == ["150101"]
    view_model.setDataSource("online")
    application.processEvents()
    assert district_map.property("schoolPointCount") == 0
    assert not district_map.property("schoolOverlay")
    assert not offline_map_checkbox.property("visible")
    assert district_map.property("travelEnabled")
    assert live_schools_map.property("travelEnabled")

    assert district_map.setProperty("travelController", None)
    application.processEvents()
    assert not district_map.findChild(QObject, "downloadRoadGraphButton").property(
        "enabled"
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
    assert suggestions_dialog.property("visible")
    assert suggestions_dialog.property("selectedDistrictCount") == len(suggested_codes)
    child("travelDistrictSortStraightDistance").click()
    application.processEvents()
    assert suggestions_dialog.property("selectedDistrictCount") == len(suggested_codes)
    assert QMetaObject.invokeMethod(
        child("applyTravelDistrictSuggestionsButton"), "click"
    )
    application.processEvents()
    assert window.property("mapLevel") == "district"
    assert set(qml_value(window, "selectedDistrictCodes")) == set(suggested_codes)
    assert QMetaObject.invokeMethod(
        district_webview,
        "runJavaScript",
        Q_ARG(
            str,
            "if (!map.getFeatureState({source: 'boundaries', sourceLayer: 'boundaries', id: '150801'}).selected)"
            " bridge.reportMapError('Huacho no quedó resaltado en el mapa');"
            "const layerIds = map.getStyle().layers.map(layer => layer.id);"
            "if (layerIds.indexOf('travel-area-fill') > layerIds.indexOf('boundary-fill')"
            " || layerIds.indexOf('travel-road-area-fill') > layerIds.indexOf('boundary-fill'))"
            " bridge.reportMapError('Las áreas de alcance ocultan los distritos seleccionados');",
        ),
    )
    QTest.qWait(250)
    assert not district_map.property("loadingError"), district_map.property(
        "loadingError"
    )


if __name__ == "__main__":
    try:
        run()
    finally:
        view_model.shutdown()
