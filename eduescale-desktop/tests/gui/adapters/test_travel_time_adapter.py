import json
import time

import pytest
from PySide6.QtCore import QCoreApplication

from eduescale.domain.travel_time import straight_line_area
from eduescale.gui.adapters.travel_time import (
    RoadGraphManager,
    TravelTimeController,
    _TravelJob,
)


def test_travel_job_only_generates_area(tmp_path, mocker):
    application = QCoreApplication.instance() or QCoreApplication([])
    expected_area = {
        "type": "FeatureCollection",
        "features": [straight_line_area((-12, -77), 3600, 20)],
    }
    mocker.patch(
        "eduescale.gui.adapters.travel_time.road_area",
        return_value=expected_area,
    )
    job = _TravelJob(1, (-12, -77), 3600, "road", "auto", 40, tmp_path)
    areas = []
    completed = []
    job.signals.areaReady.connect(
        lambda _request, method, area, _timings: areas.append(
            (method, json.loads(area))
        )
    )
    job.signals.completed.connect(completed.append)

    job.run()
    application.processEvents()

    assert [method for method, _area in areas] == ["road-circle", "road"]
    assert areas[1][1] == expected_area
    assert completed == [1]


def test_controller_discards_outdated_area(tmp_path):
    application = QCoreApplication.instance() or QCoreApplication([])
    controller = TravelTimeController(RoadGraphManager(tmp_path))
    old_request = controller._request_id
    controller.invalidate()
    controller._area_ready(old_request, "road", "{}", {"preparation": 1})
    controller._completed(old_request)
    application.processEvents()
    assert not controller.hasArea
    assert controller.timings == {}
    controller.shutdown()


def test_controller_keeps_straight_area_when_road_calculation_fails(tmp_path):
    controller = TravelTimeController(RoadGraphManager(tmp_path))
    areas = []
    controller.areaReady.connect(
        lambda request, method, data: areas.append((method, data))
    )
    controller._area_ready(controller._request_id, "straight", "{}", {})
    controller._failed(controller._request_id, "Sin red vial")
    assert areas == [("straight", "{}")]
    assert controller.hasArea
    assert "Sin red vial" in controller.status
    controller.shutdown()


def test_combined_job_publishes_both_areas_and_preserves_partial_failure(
    tmp_path, mocker
):
    straight = {"type": "Feature", "geometry": None}
    road = {
        "type": "FeatureCollection",
        "features": [straight_line_area((-12, -77), 3600, 20)],
    }
    mocker.patch(
        "eduescale.gui.adapters.travel_time.straight_line_area", return_value=straight
    )
    road_area = mocker.patch(
        "eduescale.gui.adapters.travel_time.road_area", return_value=road
    )
    job = _TravelJob(1, (-12, -77), 3600, "both", "auto", 40, tmp_path)
    areas = []
    job.signals.areaReady.connect(
        lambda _request, method, area, _timings: areas.append(
            (method, json.loads(area))
        )
    )
    job.run()
    assert areas[0] == ("straight", straight)
    assert areas[1][0] == "road-circle"
    assert areas[2] == ("road", road)

    road_area.side_effect = OSError("Red vial no disponible")
    failed_job = _TravelJob(2, (-12, -77), 3600, "both", "auto", 40, tmp_path)
    failures = []
    areas.clear()
    failed_job.signals.areaReady.connect(
        lambda _request, method, area, _timings: areas.append(
            (method, json.loads(area))
        )
    )
    failed_job.signals.failed.connect(lambda _request, error: failures.append(error))
    failed_job.run()
    assert areas == [("straight", straight)]
    assert failures == ["Red vial no disponible"]


def test_selected_school_distance_and_time_are_calculated_on_demand(tmp_path):
    application = QCoreApplication.instance() or QCoreApplication([])
    controller = TravelTimeController(RoadGraphManager(tmp_path))
    controller.calculateSchoolDistanceTime(
        "school",
        0,
        0,
        0,
        1,
        "straight",
        "auto",
        60,
    )
    deadline = time.monotonic() + 5
    while (
        controller.schoolMetrics.get("straight", {}).get("state") != "ready"
        and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.01)

    metrics = controller.schoolMetrics["straight"]
    assert metrics["state"] == "ready"
    assert controller.schoolMetricsSchoolId == "school"
    assert 111 < metrics["distanceKm"] < 112
    assert 6600 < metrics["seconds"] < 6750
    controller.shutdown()


def test_selected_school_metrics_report_invalid_coordinates(tmp_path):
    application = QCoreApplication.instance() or QCoreApplication([])
    controller = TravelTimeController(RoadGraphManager(tmp_path))
    controller.calculateSchoolDistanceTime(
        "school",
        91,
        0,
        0,
        0,
        "straight",
        "auto",
        60,
    )
    application.processEvents()
    assert controller.schoolMetricsSchoolId == "school"
    assert "coordenadas válidas" in controller.schoolMetricsError
    assert controller.schoolMetrics == {}
    controller.shutdown()


def test_selected_school_metrics_preserve_straight_when_graph_is_missing(tmp_path):
    application = QCoreApplication.instance() or QCoreApplication([])
    controller = TravelTimeController(RoadGraphManager(tmp_path))
    controller.calculateSchoolDistanceTime("school", 0, 0, 0, 1, "both", "auto", 60)
    deadline = time.monotonic() + 5
    while (
        controller.schoolMetrics["straight"]["state"] != "ready"
        and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.01)
    assert controller.schoolMetrics["straight"]["state"] == "ready"
    assert controller.schoolMetrics["road"]["state"] == "error"
    assert controller.schoolMetrics["road"]["error"]
    controller.shutdown()


def test_selected_school_metrics_calculate_both_and_discard_stale_results(
    tmp_path, mocker
):
    application = QCoreApplication.instance() or QCoreApplication([])
    graph = RoadGraphManager(tmp_path)
    if not graph.supported:
        pytest.skip("Road routing requires Python 3.12 or newer")
    graph.path.parent.mkdir(parents=True)
    graph.path.touch()
    road_metrics = mocker.patch(
        "eduescale.gui.adapters.travel_time.road_metrics", return_value=(17.5, 1200.0)
    )
    controller = TravelTimeController(graph)
    controller.calculateSchoolDistanceTime("school", 0, 0, 0, 1, "both", "auto", 60)
    request_id = controller._school_metrics_request_id
    deadline = time.monotonic() + 5
    while (
        controller.schoolMetrics["road"]["state"] == "loading"
        and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.01)
    assert controller.schoolMetrics["straight"]["state"] == "ready"
    assert controller.schoolMetrics["road"] == {
        "state": "ready",
        "distanceKm": 17.5,
        "seconds": 1200.0,
    }
    road_metrics.assert_called_once()

    road_metrics.side_effect = RuntimeError("Ruta no disponible")
    controller.calculateSchoolDistanceTime("school", 0, 0, 0, 1, "both", "auto", 60)
    deadline = time.monotonic() + 5
    while (
        controller.schoolMetrics["road"]["state"] == "loading"
        and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.01)
    assert controller.schoolMetrics["straight"]["state"] == "ready"
    assert controller.schoolMetrics["road"]["error"] == "Ruta no disponible"
    request_id = controller._school_metrics_request_id
    controller.clearSchoolMetrics()
    controller._school_metrics_completed(request_id, "school", "road", 2, 3)
    controller._school_metrics_failed(request_id, "school", "road", "stale")
    assert controller.schoolMetrics == {}
    controller.shutdown()


def test_district_distance_time_calculations_include_both_methods(tmp_path, mocker):
    application = QCoreApplication.instance() or QCoreApplication([])
    graph = RoadGraphManager(tmp_path)
    if not graph.supported:
        pytest.skip("Road routing requires Python 3.12 or newer")
    graph.path.parent.mkdir(parents=True)
    graph.path.touch()
    road_metrics = mocker.patch(
        "eduescale.gui.adapters.travel_time.road_metrics_many",
        return_value=[(17.5, 1200.0), None],
    )
    controller = TravelTimeController(graph)
    destinations = [
        {"code": "150101", "latitude": 0, "longitude": 1},
        {"code": "150102", "latitude": 0, "longitude": 2},
    ]

    controller.calculateDistrictDistanceTimes(
        json.dumps(destinations), 0, 0, "auto", 60
    )
    deadline = time.monotonic() + 5
    while controller.districtMetricsBusy and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.01)

    metrics = controller.districtMetrics
    assert not controller.districtMetricsBusy
    assert metrics["150101"]["straight"]["state"] == "ready"
    assert 111 < metrics["150101"]["straight"]["distanceKm"] < 112
    assert metrics["150101"]["road"] == {
        "state": "ready",
        "distanceKm": 17.5,
        "seconds": 1200.0,
    }
    assert metrics["150102"]["road"]["state"] == "error"
    road_metrics.assert_called_once()
    controller.shutdown()


def test_district_metrics_keep_straight_values_when_road_graph_is_missing(tmp_path):
    application = QCoreApplication.instance() or QCoreApplication([])
    controller = TravelTimeController(RoadGraphManager(tmp_path))

    controller.calculateDistrictDistanceTimes(
        json.dumps([{"code": "150101", "latitude": 0, "longitude": 1}]),
        0,
        0,
        "auto",
        60,
    )
    deadline = time.monotonic() + 5
    while controller.districtMetricsBusy and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.01)

    metrics = controller.districtMetrics["150101"]
    assert metrics["straight"]["state"] == "ready"
    assert metrics["road"]["state"] == "error"
    assert "Descarga primero" in metrics["road"]["error"]
    controller.shutdown()
