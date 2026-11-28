import json
import time

from PySide6.QtCore import QCoreApplication

from eduescale.gui.adapters.travel_time import (
    RoadGraphManager,
    TravelTimeController,
    _TravelJob,
)


def test_travel_job_only_generates_area(tmp_path, mocker):
    application = QCoreApplication.instance() or QCoreApplication([])
    expected_area = {"type": "FeatureCollection", "features": []}
    mocker.patch(
        "eduescale.gui.adapters.travel_time.road_area",
        return_value=expected_area,
    )
    job = _TravelJob(1, (-12, -77), 3600, "road", "auto", 40, tmp_path)
    areas = []
    completed = []
    job.signals.areaReady.connect(
        lambda _request, area, _timings: areas.append(json.loads(area))
    )
    job.signals.completed.connect(completed.append)

    job.run()
    application.processEvents()

    assert areas == [expected_area]
    assert completed == [1]


def test_controller_discards_outdated_area(tmp_path):
    application = QCoreApplication.instance() or QCoreApplication([])
    controller = TravelTimeController(RoadGraphManager(tmp_path))
    old_request = controller._request_id
    controller.invalidate()
    controller._area_ready(old_request, "{}", {"preparation": 1})
    controller._completed(old_request)
    application.processEvents()
    assert not controller.hasArea
    assert controller.timings == {}
    controller.shutdown()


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
    while not controller.schoolMetricsReady and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.01)

    assert controller.schoolMetricsReady
    assert controller.schoolMetricsSchoolId == "school"
    assert 111 < controller.schoolMetricsDistanceKm < 112
    assert 6600 < controller.schoolMetricsSeconds < 6750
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
    assert not controller.schoolMetricsBusy
    controller.shutdown()
