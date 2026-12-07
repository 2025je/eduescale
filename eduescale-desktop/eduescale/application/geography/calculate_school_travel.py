from collections.abc import Callable

from eduescale.domain.travel_time import straight_line_seconds

Coordinates = tuple[float, float]
StraightTime = Callable[[Coordinates, Coordinates, float], float]
TravelMetrics = tuple[float, float]
RoadMetrics = Callable[
    [Coordinates, Coordinates, str, Callable[[], bool]], TravelMetrics
]


class CalculateSchoolTravel:
    def __init__(self, straight_time: StraightTime = straight_line_seconds):
        self._straight_time = straight_time

    def straight(
        self, origin: Coordinates, destination: Coordinates, speed: float
    ) -> TravelMetrics:
        seconds = self._straight_time(origin, destination, speed)
        return seconds * speed / 3600, seconds

    def road(
        self,
        origin: Coordinates,
        destination: Coordinates,
        transport: str,
        cancelled: Callable[[], bool],
        calculate: RoadMetrics,
    ) -> TravelMetrics:
        return calculate(origin, destination, transport, cancelled)
