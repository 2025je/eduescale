import json

import pytest

from eduescale.application.errors import SearchCancelled
from eduescale.domain.travel_time import straight_line_area
from eduescale.gui.adapters.travel_time import (
    RoadGraphManager,
    TravelTimeController,
    _DownloadJob,
    _TravelJob,
)


def test_travel_job_only_generates_area(tmp_path, mocker, qtbot):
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
    job.signals.areaReady.connect(
        lambda _request, method, area, _timings: areas.append(
            (method, json.loads(area))
        )
    )
    with qtbot.waitSignal(job.signals.completed, timeout=5000) as completed:
        job.run()

    assert [method for method, _area in areas] == ["road-circle", "road"]
    assert areas[1][1] == expected_area
    assert completed.args == [1]


def test_controller_discards_outdated_area(tmp_path, qtbot):
    controller = TravelTimeController(RoadGraphManager(tmp_path))
    old_request = controller._request_id
    controller.invalidate()
    with qtbot.assertNotEmitted(controller.areaReady):
        controller._area_ready(old_request, "road", "{}", {"preparation": 1})
        controller._completed(old_request)
    assert not controller.hasArea
    assert controller.timings == {}
    controller.shutdown()


def test_controller_keeps_straight_area_when_road_calculation_fails(tmp_path, qtbot):
    controller = TravelTimeController(RoadGraphManager(tmp_path))
    areas = []
    controller.areaReady.connect(
        lambda request, method, data: areas.append((method, data))
    )
    with qtbot.waitSignal(controller.areaReady, timeout=5000) as signal:
        controller._area_ready(controller._request_id, "straight", "{}", {})
    assert signal.args == [controller._request_id, "straight", "{}"]
    with (
        qtbot.assertNotEmitted(controller.areaReady),
        qtbot.waitSignal(controller.stateChanged, timeout=5000),
    ):
        controller._failed(controller._request_id, "Sin red vial")
    assert areas == [("straight", "{}")]
    assert controller.hasArea
    assert "Sin red vial" in controller.status
    controller.shutdown()


def test_combined_job_publishes_both_areas_and_preserves_partial_failure(
    tmp_path, mocker, qtbot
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
    with qtbot.waitSignal(job.signals.completed, timeout=5000) as completed:
        job.run()
    assert completed.args == [1]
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
    with qtbot.waitSignal(failed_job.signals.failed, timeout=5000) as failed:
        failed_job.run()
    assert areas == [("straight", straight)]
    assert failures == ["Red vial no disponible"]
    assert failed.args == [2, "Red vial no disponible"]


def test_selected_school_distance_and_time_are_calculated_on_demand(tmp_path, qtbot):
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
    qtbot.waitUntil(
        lambda: controller.schoolMetrics.get("straight", {}).get("state") == "ready",
        timeout=5000,
    )

    metrics = controller.schoolMetrics["straight"]
    assert metrics["state"] == "ready"
    assert controller.schoolMetricsSchoolId == "school"
    assert 111 < metrics["distanceKm"] < 112
    assert 6600 < metrics["seconds"] < 6750
    controller.shutdown()


def test_selected_school_metrics_report_invalid_coordinates(tmp_path):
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
    assert controller.schoolMetricsSchoolId == "school"
    assert "coordenadas válidas" in controller.schoolMetricsError
    assert controller.schoolMetrics == {}
    controller.shutdown()


def test_selected_school_metrics_preserve_straight_when_graph_is_missing(
    tmp_path, qtbot
):
    controller = TravelTimeController(RoadGraphManager(tmp_path))
    controller.calculateSchoolDistanceTime("school", 0, 0, 0, 1, "both", "auto", 60)
    qtbot.waitUntil(
        lambda: controller.schoolMetrics["straight"]["state"] == "ready",
        timeout=5000,
    )
    assert controller.schoolMetrics["straight"]["state"] == "ready"
    assert controller.schoolMetrics["road"]["state"] == "error"
    assert controller.schoolMetrics["road"]["error"]
    controller.shutdown()


def test_selected_school_metrics_calculate_both_and_discard_stale_results(
    tmp_path, mocker, qtbot
):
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
    qtbot.waitUntil(
        lambda: controller.schoolMetrics["road"]["state"] != "loading",
        timeout=5000,
    )
    assert controller.schoolMetrics["straight"]["state"] == "ready"
    assert controller.schoolMetrics["road"] == {
        "state": "ready",
        "distanceKm": 17.5,
        "seconds": 1200.0,
    }
    road_metrics.assert_called_once()

    road_metrics.side_effect = RuntimeError("Ruta no disponible")
    controller.calculateSchoolDistanceTime("school", 0, 0, 0, 1, "both", "auto", 60)
    qtbot.waitUntil(
        lambda: controller.schoolMetrics["road"]["state"] != "loading",
        timeout=5000,
    )
    assert controller.schoolMetrics["straight"]["state"] == "ready"
    assert controller.schoolMetrics["road"]["error"] == "Ruta no disponible"
    request_id = controller._school_metrics_request_id
    controller.clearSchoolMetrics()
    controller._school_metrics_completed(request_id, "school", "road", 2, 3)
    controller._school_metrics_failed(request_id, "school", "road", "stale")
    assert controller.schoolMetrics == {}
    controller.shutdown()


def test_district_distance_time_calculations_include_both_methods(
    tmp_path, mocker, qtbot
):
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
    qtbot.waitUntil(lambda: not controller.districtMetricsBusy, timeout=5000)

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


def test_district_metrics_keep_straight_values_when_road_graph_is_missing(
    tmp_path, qtbot
):
    controller = TravelTimeController(RoadGraphManager(tmp_path))

    controller.calculateDistrictDistanceTimes(
        json.dumps([{"code": "150101", "latitude": 0, "longitude": 1}]),
        0,
        0,
        "auto",
        60,
    )
    qtbot.waitUntil(lambda: not controller.districtMetricsBusy, timeout=5000)

    metrics = controller.districtMetrics["150101"]
    assert metrics["straight"]["state"] == "ready"
    assert metrics["road"]["state"] == "error"
    assert "Descarga primero" in metrics["road"]["error"]
    controller.shutdown()


def test_graph_manager_download_reports_progress_and_completion(
    tmp_path, mocker, qtbot
):
    def download(path, cancelled, progress):
        assert not cancelled()
        path.parent.mkdir(parents=True)
        path.write_bytes(b"graph")
        progress(1, 2)
        progress(2, 2)

    mocker.patch(
        "eduescale.gui.adapters.travel_time.download_graph", side_effect=download
    )
    manager = RoadGraphManager(tmp_path)
    if not manager.supported:
        pytest.skip("Road routing requires Python 3.12 or newer")
    manager.download()
    qtbot.waitUntil(lambda: not manager.busy, timeout=5000)
    assert manager.available
    assert manager.progress == 1
    assert manager.error == ""
    manager.shutdown()


def test_graph_manager_download_exposes_failure(tmp_path, mocker, qtbot):
    mocker.patch(
        "eduescale.gui.adapters.travel_time.download_graph",
        side_effect=OSError("network unavailable"),
    )
    manager = RoadGraphManager(tmp_path)
    if not manager.supported:
        pytest.skip("Road routing requires Python 3.12 or newer")
    manager.download()
    qtbot.waitUntil(lambda: not manager.busy, timeout=5000)
    assert manager.error == "network unavailable"
    assert not manager.available
    manager.shutdown()


@pytest.mark.parametrize("cancelled", [False, True])
def test_download_job_reports_failure_or_cancellation(
    tmp_path, mocker, qtbot, cancelled
):
    error = SearchCancelled() if cancelled else OSError("download failed")
    mocker.patch("eduescale.gui.adapters.travel_time.download_graph", side_effect=error)
    job = _DownloadJob(tmp_path / "graph")
    failures = []
    completions = []
    job.signals.failed.connect(failures.append)
    job.signals.completed.connect(lambda: completions.append(True))
    with qtbot.waitSignal(job.signals.finished, timeout=5000):
        job.run()
    assert failures == ([] if cancelled else ["download failed"])
    assert completions == []


@pytest.mark.parametrize(
    ("latitude", "minutes", "method", "transport", "speed", "message"),
    [
        (91, 60, "straight", "auto", 60, "punto de partida"),
        (0, 0, "straight", "auto", 60, "tiempo"),
        (0, 60, "unknown", "auto", 60, "tiempo"),
        (0, 60, "straight", "bicycle", 60, "transporte"),
        (0, 60, "road", "auto", 60, "red vial"),
    ],
)
def test_area_calculation_rejects_invalid_requests(
    tmp_path, latitude, minutes, method, transport, speed, message
):
    manager = RoadGraphManager(tmp_path)
    if method == "road" and not manager.supported:
        pytest.skip("Road routing requires Python 3.12 or newer")
    controller = TravelTimeController(manager)
    controller.calculate(latitude, 0, minutes, method, transport, speed)
    assert message in controller.status
    assert not controller.busy
    assert not controller.hasArea
    controller.shutdown()


def test_area_rendering_tracks_errors_and_ignores_stale_requests(tmp_path):
    controller = TravelTimeController(RoadGraphManager(tmp_path))
    request_id = controller._request_id
    controller._area_ready(request_id, "straight", "{}", {"calculation": 1})
    controller.reportAreaRendering(request_id, 0.5, "")
    assert controller.timings == {"calculation": 1, "rendering": 0.5}
    controller.reportAreaRendering(request_id, 0, "render failed")
    assert controller.timings == {"calculation": 1, "renderError": "render failed"}
    controller.reportAreaRendering(request_id, -1, "")
    assert controller.timings["renderError"] == "La duración del dibujo no es válida."
    controller.reportAreaRendering(request_id - 1, 1, "")
    assert "rendering" not in controller.timings
    controller.invalidate()
    assert controller.timings == {}
    controller.shutdown()


@pytest.mark.parametrize(
    ("destinations", "latitude", "longitude", "transport", "speed", "message"),
    [
        ("[]", 91, 0, "auto", 60, "origen"),
        ("[]", 0, 0, "bicycle", 60, "transporte"),
        ("[]", 0, 0, "auto", 0, "velocidad"),
        ("not json", 0, 0, "auto", 60, "lista"),
        ("[]", 0, 0, "auto", 60, "destinos"),
        ('["invalid"]', 0, 0, "auto", 60, "distritos"),
        (
            '[{"code":"150101","latitude":true,"longitude":0}]',
            0,
            0,
            "auto",
            60,
            "punto",
        ),
        ('[{"code":"bad","latitude":0,"longitude":0}]', 0, 0, "auto", 60, "punto"),
    ],
)
def test_district_metrics_reject_invalid_input(
    tmp_path, destinations, latitude, longitude, transport, speed, message
):
    controller = TravelTimeController(RoadGraphManager(tmp_path))
    controller.calculateDistrictDistanceTimes(
        destinations, latitude, longitude, transport, speed
    )
    assert message in controller.districtMetricsError
    assert not controller.districtMetricsBusy
    assert controller.districtMetrics == {}
    controller.shutdown()
