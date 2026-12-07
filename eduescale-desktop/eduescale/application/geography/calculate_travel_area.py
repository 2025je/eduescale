from collections.abc import Callable

from eduescale.domain.travel_time import road_extent_circle, straight_line_area

Coordinates = tuple[float, float]
Area = dict[str, object]
StraightArea = Callable[[Coordinates, float, float], Area]
RoadArea = Callable[
    [Coordinates, int, str, Callable[[], bool], Callable[[float, float], None]], Area
]


class CalculateTravelArea:
    def __init__(self, straight_area: StraightArea = straight_line_area):
        self._straight_area = straight_area

    def straight(self, origin: Coordinates, seconds: float, speed: float) -> Area:
        return self._straight_area(origin, seconds, speed)

    def road(
        self,
        origin: Coordinates,
        seconds: float,
        transport: str,
        cancelled: Callable[[], bool],
        timings: Callable[[float, float], None],
        calculate: RoadArea,
    ) -> tuple[Area, Area]:
        area = calculate(origin, int(seconds / 60), transport, cancelled, timings)
        return road_extent_circle(origin, area), area
