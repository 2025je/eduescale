import pytest

from eduescale.application.geography.calculate_school_travel import (
    CalculateSchoolTravel,
)
from eduescale.application.geography.calculate_travel_area import CalculateTravelArea
from eduescale.domain.travel_time import straight_line_area


def test_school_travel_calculates_straight_and_forwards_road_arguments(mocker):
    calculator = CalculateSchoolTravel()
    distance, seconds = calculator.straight((0, 0), (0, 1), 60)
    assert 111 < distance < 112
    assert 6600 < seconds < 6750
    road = mocker.Mock(return_value=(17.5, 1200.0))
    cancelled = mocker.Mock(return_value=False)
    assert calculator.road((0, 0), (0, 1), "auto", cancelled, road) == (17.5, 1200.0)
    road.assert_called_once_with((0, 0), (0, 1), "auto", cancelled)
    with pytest.raises(ValueError):
        calculator.straight((0, 0), (0, 1), 0)


def test_travel_area_calculates_road_extent_and_forwards_cancellation(mocker):
    calculator = CalculateTravelArea()
    road_area = {
        "type": "FeatureCollection",
        "features": [straight_line_area((0, 0), 1800, 30)],
    }
    road = mocker.Mock(return_value=road_area)
    cancelled = mocker.Mock(return_value=False)
    timings = mocker.Mock()
    circle, area = calculator.road((0, 0), 1859, "auto", cancelled, timings, road)
    assert area == road_area
    assert circle["geometry"]["type"] == "Polygon"
    road.assert_called_once_with((0, 0), 30, "auto", cancelled, timings)
