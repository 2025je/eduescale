import json
import os
import threading

from PySide6.QtCore import Q_ARG, QMetaObject, QTimer

from eduescale.gui.adapters import travel_jobs

from .qml_smoke_common import (
    child,
    district_map,
    district_webview,
    qml_value,
    select_map_codes,
    view_model,
    wait_for_web_condition,
    window,
)


def run(qtbot):
    phase = os.environ["EDUESCALE_QML_STATE_PHASE"]
    searches = child("filterSetsModel")
    public = child("publicManagement")
    primary = child("primaryLevel")
    cluster = district_map.property("schoolClusterCheckBox")
    minutes = district_map.property("travelMinutes")
    bands = district_map.property("travelBandsCheckBox")
    speed = district_map.property("travelSpeed")
    transport = district_map.property("travelTransport")
    style = district_map.property("mapStyleSelector")
    options = child("eduEscaleOptionsDialog")
    tabs = child("locationTabs")
    department = child("departmentCombo")
    province = child("provinceCombo")
    district = child("districtCombo")
    results_map = child("liveSchoolsMap")
    results_minutes = results_map.property("travelMinutes")
    results_bands = results_map.property("travelBandsCheckBox")
    results_cluster = results_map.property("schoolClusterCheckBox")
    if phase == "write":
        assert not bands.property("checked")
        assert not results_bands.property("checked")
        qtbot.waitUntil(lambda: district_map.property("mapReady"), timeout=10000)
        window.setProperty("windowStateReady", True)
        window.resize(1030, 700)
        qtbot.waitUntil(lambda: window.width() == 1030 and window.height() == 700)
        window.setPosition(30, 40)
        assert QMetaObject.invokeMethod(window, "saveWindowState")
        window.showMaximized()
        qtbot.waitUntil(lambda: window.visibility() == window.Visibility.Maximized)
        assert QMetaObject.invokeMethod(window, "saveWindowState")
        geometry = json.loads(view_model.loadUiState("window"))
        assert geometry == {"x": 30, "y": 40, "maximized": True}
        window.showNormal()
        public.click()
        primary.click()
        select_map_codes(qtbot, district_webview, district_map, ["150101"])
        assert QMetaObject.invokeMethod(window, "addFilterSet")
        assert searches.property("count") == 1
        tabs.setProperty("currentIndex", 1)
        department.setProperty("currentIndex", 1)
        assert QMetaObject.invokeMethod(department, "activated", Q_ARG(int, 1))
        qtbot.waitUntil(lambda: len(qml_value(department, "model")) > 1)
        qtbot.waitUntil(lambda: len(qml_value(province, "model")) > 1)
        province.setProperty("currentIndex", 1)
        assert QMetaObject.invokeMethod(province, "activated", Q_ARG(int, 1))
        qtbot.waitUntil(lambda: len(qml_value(district, "model")) > 1)
        district.setProperty("currentIndex", 1)
        assert QMetaObject.invokeMethod(district, "activated", Q_ARG(int, 1))
        assert QMetaObject.invokeMethod(
            district_map, "selectMapStyle", Q_ARG("QVariant", "dark")
        )
        cluster.setProperty("checked", True)
        minutes.setProperty("value", 37)
        bands.setProperty("checked", True)
        transport.setProperty("currentIndex", 1)
        speed.setProperty("value", 8)
        results_minutes.setProperty("value", 23)
        results_bands.setProperty("checked", True)
        results_cluster.setProperty("checked", True)
        options.setProperty("compressed", True)
        child("eduEscalePasswordField").setProperty("text", "never-persist-this")
        assert QMetaObject.invokeMethod(
            district_webview,
            "runJavaScript",
            Q_ARG(
                str,
                "window.restoreMapCamera({longitude:-76.5,latitude:-10,zoom:5})",
            ),
        )
        qtbot.waitUntil(
            lambda: (
                bool(qml_value(district_map, "savedCamera"))
                and abs(qml_value(district_map, "savedCamera")["zoom"] - 5) < 0.01
            ),
            timeout=10000,
        )
        qtbot.waitUntil(
            lambda: (
                json.loads(view_model.loadUiState("search")).get("district") == "150101"
            ),
            timeout=5000,
        )
        assert QMetaObject.invokeMethod(window, "saveUiStateOnExit")
        assert QMetaObject.invokeMethod(
            child("textScaleSelector"), "activated", Q_ARG(int, 1)
        )
        assert "never-persist-this" not in view_model.loadUiState("export")
        saved = json.loads(view_model.loadUiState("selectionMap"))
        assert saved["camera"] is not None, (
            saved,
            qml_value(district_map, "savedCamera"),
        )
    else:
        assert window.property("textScale") == 1.25
        assert child("textScaleSelector").property("currentText") == "125%"
        assert (window.width(), window.height()) == (1030, 700)
        assert public.property("checked")
        assert primary.property("checked")
        assert qml_value(window, "selectedDistrictCodes") == ["150101"]
        assert searches.property("count") == 1
        assert tabs.property("currentIndex") == 1
        qtbot.waitUntil(lambda: department.property("currentValue") == "15")
        qtbot.waitUntil(lambda: province.property("currentValue") == "1501")
        qtbot.waitUntil(lambda: district.property("currentValue") == "150101")
        tabs.setProperty("currentIndex", 0)
        qtbot.waitUntil(lambda: bool(district_map.property("mapReady")), timeout=10000)
        assert style.property("currentValue") == "dark"
        assert cluster.property("checked")
        assert minutes.property("value") == 37
        assert bands.property("checked")
        assert transport.property("currentIndex") == 1
        assert speed.property("value") == 8
        assert options.property("compressed")
        assert results_minutes.property("value") == 23
        assert results_bands.property("checked")
        assert results_cluster.property("checked")
        wait_for_web_condition(
            qtbot,
            district_webview,
            district_map,
            "Math.abs(map.getZoom() - 5) < 0.01"
            " && Math.abs(map.getCenter().lng + 76.5) < 0.01"
            " && Math.abs(map.getCenter().lat + 10) < 0.01",
            "La cámara del mapa no se restauró",
        )
        graph = view_model._travel_times._graph
        if graph.supported:
            graph.path.parent.mkdir(parents=True, exist_ok=True)
            graph.path.touch()
            started = threading.Event()
            release = threading.Event()
            original_road_area = travel_jobs.road_area

            def slow_road_area(*args, **kwargs):
                started.set()
                if not release.wait(10):
                    raise TimeoutError("El cálculo de prueba no fue liberado.")
                return {
                    "type": "FeatureCollection",
                    "features": [
                        travel_jobs.straight_line_area((-12.05, -77.03), 3600, 20)
                    ],
                }

            travel_jobs.road_area = slow_road_area
            try:
                graph.stateChanged.emit()
                assert QMetaObject.invokeMethod(
                    district_webview,
                    "runJavaScript",
                    Q_ARG(str, "travelLayer.setOrigin([-77.03, -12.05])"),
                )
                qtbot.waitUntil(started.is_set, timeout=10000)
                assert view_model._travel_times.offline_controller.busy
                QTimer.singleShot(0, public.click)
                qtbot.waitUntil(lambda: not public.property("checked"), timeout=2000)
                assert view_model._travel_times.offline_controller.busy
            finally:
                release.set()
                travel_jobs.road_area = original_road_area
