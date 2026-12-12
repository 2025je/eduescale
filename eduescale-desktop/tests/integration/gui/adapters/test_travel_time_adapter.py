import json
import logging
import sys
import threading
from types import SimpleNamespace

import pytest

from eduescale.application.errors import SearchCancelled
from eduescale.domain.travel_time import straight_line_area, straight_line_seconds
from eduescale.gui.adapters import travel_time
from eduescale.gui.adapters.road_graph import DownloadJob, RoadGraphManager
from eduescale.gui.adapters.travel_jobs import SchoolMetricsJob, TravelJob, tracked_job
from eduescale.gui.adapters.travel_time import TravelTimeController


@pytest.fixture
def graph(tmp_path):
    manager = RoadGraphManager(tmp_path)
    yield manager
    manager.shutdown()


@pytest.fixture
def controller(graph):
    instance = TravelTimeController(graph)
    yield instance
    instance.shutdown()


def test_travel_jobs_are_not_reexported_from_controller_module():
    for name in ("TravelJob", "SchoolMetricsJob", "DistrictMetricsJob", "DownloadJob"):
        assert not hasattr(travel_time, name)


@pytest.mark.parametrize(
    ("mode", "outcome"),
    [("success", "Completada"), ("failure", "Fallida"), ("cancel", "Cancelada")],
)
def test_travel_job_records_outcome_without_location_details(
    tmp_path, mocker, caplog, mode, outcome
):
    if mode == "failure":
        mocker.patch(
            "eduescale.gui.adapters.travel_jobs.road_area",
            side_effect=OSError("sensitive details"),
        )
    job = TravelJob(
        1,
        (-12, -77),
        3600,
        "road" if mode == "failure" else "straight",
        "auto",
        40,
        tmp_path,
    )
    if mode == "cancel":
        job.cancelled.set()
    with caplog.at_level(logging.INFO, logger="eduescale.task_timings"):
        job.run()
    records = [r for r in caplog.records if r.name == "eduescale.task_timings"]
    assert len(records) == 1
    assert records[0].task_outcome == outcome
    assert records[0].task_name == "Calcular área de alcance"
    assert "-77" not in records[0].getMessage()
    assert "sensitive details" not in records[0].getMessage()


def test_tracked_job_reraises_unexpected_errors_but_still_finishes():
    finished = []

    class Job:
        request_id = 7
        signals = SimpleNamespace(finished=SimpleNamespace(emit=finished.append))

        @tracked_job("Tarea", "fallo", reraise=True)
        def run(self) -> bool:
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        Job().run()
    assert finished == [7]


def test_travel_job_only_generates_area(tmp_path, mocker, qtbot):
    expected_area = {
        "type": "FeatureCollection",
        "features": [straight_line_area((-12, -77), 3600, 20)],
    }
    mocker.patch(
        "eduescale.gui.adapters.travel_jobs.road_area",
        return_value=expected_area,
    )
    job = TravelJob(1, (-12, -77), 3600, "road", "auto", 40, tmp_path)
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


def test_banded_travel_job_emits_five_kilometer_radius(tmp_path, mocker, qtbot):
    origin = (-12, -77)
    area = {
        "type": "FeatureCollection",
        "features": [straight_line_area(origin, 3600, 20)],
    }
    road = mocker.patch(
        "eduescale.gui.adapters.travel_jobs.road_area", return_value=area
    )
    job = TravelJob(1, origin, 3600, "road", "auto", 40, tmp_path, bands=True)
    areas = []
    job.signals.areaReady.connect(
        lambda _request, method, data, _timings: areas.append(
            (method, json.loads(data))
        )
    )

    with qtbot.waitSignal(job.signals.completed, timeout=5000):
        job.run()

    assert road.call_args.kwargs["bands"] is True
    assert [method for method, _ in areas] == ["road-radius", "road"]
    point = areas[0][1]["geometry"]["coordinates"][0][0]
    assert straight_line_seconds(origin, (point[1], point[0]), 5) == pytest.approx(3600)


def test_controller_discards_outdated_area(controller, mocker, qtbot):
    worker_finished = threading.Event()
    delivered = threading.Event()

    class ObservedTravelJob(TravelJob):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.signals.finished.connect(lambda _request: delivered.set())

        def run(self):
            try:
                super().run()
            finally:
                worker_finished.set()

    mocker.patch("eduescale.gui.adapters.travel_jobs.TravelJob", ObservedTravelJob)
    controller.calculate(0, 0, 60, "straight", "auto", 60)
    assert worker_finished.wait(5)
    controller.invalidate()
    with qtbot.assertNotEmitted(controller.areaReady):
        qtbot.waitUntil(delivered.is_set, timeout=5000)
    assert not controller.hasArea
    assert controller.timings == {}


def test_controller_keeps_straight_area_when_road_calculation_fails(
    controller, mocker, qtbot
):
    class PartialFailureJob(TravelJob):
        def run(self):
            self.signals.areaReady.emit(self.request_id, "straight", "{}", {})
            self.signals.failed.emit(self.request_id, "Sin red vial")
            self.signals.finished.emit(self.request_id)

    mocker.patch("eduescale.gui.adapters.travel_jobs.TravelJob", PartialFailureJob)
    areas = []
    controller.areaReady.connect(
        lambda request, method, data: areas.append((method, data))
    )
    controller.calculate(0, 0, 60, "straight", "auto", 60)
    qtbot.waitUntil(lambda: "Sin red vial" in controller.status, timeout=5000)
    assert areas == [("straight", "{}")]
    assert controller.hasArea


def test_combined_job_publishes_both_areas_and_preserves_partial_failure(
    tmp_path, mocker, qtbot
):
    straight = {"type": "Feature", "geometry": None}
    road = {
        "type": "FeatureCollection",
        "features": [straight_line_area((-12, -77), 3600, 20)],
    }
    mocker.patch(
        "eduescale.gui.adapters.travel_jobs.straight_line_area", return_value=straight
    )
    road_area = mocker.patch(
        "eduescale.gui.adapters.travel_jobs.road_area", return_value=road
    )
    job = TravelJob(1, (-12, -77), 3600, "both", "auto", 40, tmp_path)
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
    failed_job = TravelJob(2, (-12, -77), 3600, "both", "auto", 40, tmp_path)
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


def test_selected_school_distance_and_time_are_calculated_on_demand(controller, qtbot):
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


def test_selected_school_metrics_report_invalid_coordinates(controller):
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


def test_selected_school_metrics_preserve_straight_when_graph_is_missing(
    controller, qtbot
):
    controller.calculateSchoolDistanceTime("school", 0, 0, 0, 1, "both", "auto", 60)
    qtbot.waitUntil(
        lambda: controller.schoolMetrics["straight"]["state"] == "ready",
        timeout=5000,
    )
    assert controller.schoolMetrics["straight"]["state"] == "ready"
    assert controller.schoolMetrics["road"]["state"] == "error"
    assert controller.schoolMetrics["road"]["error"]


def test_selected_school_metrics_calculate_both_and_report_failure(
    graph, controller, mocker, qtbot
):
    if not graph.supported:
        pytest.skip("Road routing requires Python 3.12 or newer")
    graph.path.parent.mkdir(parents=True)
    graph.path.touch()
    road_metrics = mocker.patch(
        "eduescale.gui.adapters.travel_jobs.road_metrics", return_value=(17.5, 1200.0)
    )
    controller.calculateSchoolDistanceTime("school", 0, 0, 0, 1, "both", "auto", 60)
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


@pytest.mark.parametrize("fails", [False, True])
def test_selected_school_discards_stale_results(controller, mocker, qtbot, fails):
    worker_finished = threading.Event()
    delivered = threading.Event()

    class ObservedSchoolJob(SchoolMetricsJob):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.signals.finished.connect(lambda _request: delivered.set())

        def run(self):
            try:
                super().run()
            finally:
                worker_finished.set()

    mocker.patch(
        "eduescale.gui.adapters.travel_jobs.SchoolMetricsJob", ObservedSchoolJob
    )
    mocker.patch(
        "eduescale.gui.adapters.travel_jobs.straight_line_seconds",
        side_effect=RuntimeError("Ruta no disponible") if fails else None,
        return_value=1200,
    )
    controller.calculateSchoolDistanceTime("school", 0, 0, 0, 1, "straight", "auto", 60)
    assert worker_finished.wait(5)
    controller.clearSchoolMetrics()
    with qtbot.assertNotEmitted(controller.stateChanged):
        qtbot.waitUntil(delivered.is_set, timeout=5000)
    assert controller.schoolMetrics == {}
    assert controller.schoolMetricsSchoolId == ""
    assert controller.schoolMetricsError == ""


def test_district_distance_time_calculations_include_both_methods(
    graph, controller, mocker, qtbot
):
    if not graph.supported:
        pytest.skip("Road routing requires Python 3.12 or newer")
    graph.path.parent.mkdir(parents=True)
    graph.path.touch()
    road_metrics = mocker.patch(
        "eduescale.gui.adapters.travel_jobs.road_metrics_many",
        return_value=[(17.5, 1200.0), None],
    )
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


def test_district_metrics_keep_straight_values_when_road_graph_is_missing(
    controller, qtbot
):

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
    expected_error = (
        "Descarga primero"
        if sys.version_info >= (3, 12)
        else "requieren Python 3.12 o superior"
    )
    assert expected_error in metrics["road"]["error"]


def test_offline_graph_manager_does_not_download(tmp_path, mocker):
    manager = RoadGraphManager(tmp_path, offline=True)
    download = mocker.patch("eduescale.gui.adapters.road_graph.download_graph")
    manager.download()
    download.assert_not_called()
    assert not manager.busy
    assert "offline" in manager.error
    manager.shutdown()


def test_graph_manager_download_reports_progress_and_completion(graph, mocker, qtbot):
    def download(path, cancelled, progress, status):
        assert not cancelled()
        path.parent.mkdir(parents=True)
        path.write_bytes(b"graph")
        status("Reintentando")
        progress(1, 2)
        progress(2, 2)

    mocker.patch(
        "eduescale.gui.adapters.road_graph.download_graph", side_effect=download
    )
    manager = graph
    if not manager.supported:
        pytest.skip("Road routing requires Python 3.12 or newer")
    manager.download()
    qtbot.waitUntil(lambda: not manager.busy, timeout=5000)
    assert manager.available
    assert manager.progress == 1
    assert manager.error == ""


def test_graph_manager_download_exposes_failure(graph, mocker, qtbot):
    mocker.patch(
        "eduescale.gui.adapters.road_graph.download_graph",
        side_effect=OSError("network unavailable"),
    )
    manager = graph
    if not manager.supported:
        pytest.skip("Road routing requires Python 3.12 or newer")
    manager.download()
    qtbot.waitUntil(lambda: not manager.busy, timeout=5000)
    assert manager.error == "network unavailable"
    assert not manager.available


def test_graph_download_progress_reports_retries_and_large_files(graph):
    manager = graph
    job = DownloadJob(manager.path)
    job.signals.progress.connect(manager._set_progress)
    job.signals.status.connect(manager._set_status)

    job._progress(3 * 1024**3, 4 * 1024**3)
    job.signals.status.emit("Reintentando")
    assert manager.progress == 0.75
    assert "3072.0 de 4096.0 MiB" in manager.progressText
    assert "Reintentando" in manager.progressText
    assert manager.progressKnown

    job._progress(0, 4 * 1024**3)
    assert manager.progress == 0


@pytest.mark.parametrize("cancelled", [False, True])
def test_download_job_reports_failure_or_cancellation(
    tmp_path, mocker, qtbot, cancelled
):
    error = SearchCancelled() if cancelled else OSError("download failed")
    mocker.patch("eduescale.gui.adapters.road_graph.download_graph", side_effect=error)
    job = DownloadJob(tmp_path / "graph")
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
    graph, controller, latitude, minutes, method, transport, speed, message
):
    if method == "road" and not graph.supported:
        pytest.skip("Road routing requires Python 3.12 or newer")
    controller.calculate(latitude, 0, minutes, method, transport, speed)
    assert message in controller.status
    assert not controller.busy
    assert not controller.hasArea


def test_area_rendering_tracks_errors_and_ignores_stale_requests(
    controller, mocker, qtbot
):
    class TimedTravelJob(TravelJob):
        def run(self):
            self.signals.areaReady.emit(
                self.request_id, "straight", "{}", {"calculation": 1}
            )
            self.signals.completed.emit(self.request_id)
            self.signals.finished.emit(self.request_id)

    mocker.patch("eduescale.gui.adapters.travel_jobs.TravelJob", TimedTravelJob)
    with qtbot.waitSignal(controller.areaReady, timeout=5000) as signal:
        controller.calculate(0, 0, 60, "straight", "auto", 60)
    request_id = signal.args[0]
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
    controller, destinations, latitude, longitude, transport, speed, message
):
    controller.calculateDistrictDistanceTimes(
        destinations, latitude, longitude, transport, speed
    )
    assert message in controller.districtMetricsError
    assert not controller.districtMetricsBusy
    assert controller.districtMetrics == {}
