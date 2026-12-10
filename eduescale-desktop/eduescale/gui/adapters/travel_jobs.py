import json
import logging
import threading
from pathlib import Path
from time import perf_counter

from PySide6.QtCore import QObject, QRunnable, Signal

from eduescale.application.errors import SearchCancelled
from eduescale.application.geography.calculate_school_travel import (
    CalculateSchoolTravel,
)
from eduescale.application.geography.calculate_travel_area import CalculateTravelArea
from eduescale.domain.travel_time import (
    straight_line_area,
    straight_line_seconds,
)
from eduescale.gui.services.task_timings import TaskTimer
from eduescale.infrastructure.routing.roads import (
    RoadActorCache,
    road_area,
    road_metrics,
    road_metrics_many,
    road_route_shape,
)

LOGGER = logging.getLogger(__name__)


class _TravelSignals(QObject):
    areaReady = Signal(int, str, str, object)
    completed = Signal(int)
    failed = Signal(int, str)
    finished = Signal(int)


class TravelJob(QRunnable):
    def __init__(
        self,
        request_id: int,
        origin: tuple[float, float],
        seconds: float,
        method: str,
        transport: str,
        speed: float,
        graph: Path,
        cache: RoadActorCache | None = None,
        bands: bool = False,
    ):
        super().__init__()
        self.request_id = request_id
        self.origin = origin
        self.seconds = seconds
        self.method = method
        self.transport = transport
        self.speed = speed
        self.graph = graph
        self.cache = cache or RoadActorCache()
        self.bands = bands
        self.queued_at = perf_counter()
        self.cancelled = threading.Event()
        self.signals = _TravelSignals()

    def run(self):
        timer = TaskTimer("Calcular área de alcance")
        try:
            calculator = CalculateTravelArea(straight_line_area)
            if self.cancelled.is_set():
                raise SearchCancelled
            if self.method in {"straight", "both"}:
                area = calculator.straight(self.origin, self.seconds, self.speed)
                self._publish_area("straight", area)
            if self.method in {"road", "both"}:
                measurements: dict[str, float] = {
                    "queue": perf_counter() - self.queued_at
                }

                def record_road_timings(preparation: float, calculation: float) -> None:
                    measurements["preparation"] = preparation
                    measurements["calculation"] = calculation

                circle, area = calculator.road(
                    self.origin,
                    self.seconds,
                    self.transport,
                    self.cancelled.is_set,
                    record_road_timings,
                    lambda origin, minutes, transport, cancelled, timings: road_area(
                        self.graph,
                        origin,
                        minutes,
                        transport,
                        cancelled,
                        cache=self.cache,
                        timings=timings,
                        **({"bands": True} if self.bands else {}),
                    ),
                )
                if self.bands:
                    self._publish_area(
                        "road-radius", straight_line_area(self.origin, 3600, 5)
                    )
                else:
                    self._publish_area("road-circle", circle)
                self._publish_area("road", area, measurements)
            if self.cancelled.is_set():
                raise SearchCancelled
            timer.finish("Completada")
            self.signals.completed.emit(self.request_id)
        except SearchCancelled:
            timer.finish("Cancelada")
        except Exception as error:
            timer.finish("Fallida")
            LOGGER.exception("Could not calculate the school travel area.")
            self.signals.failed.emit(self.request_id, str(error))
        finally:
            self.signals.finished.emit(self.request_id)

    def _publish_area(
        self,
        method: str,
        area: dict[str, object],
        measurements: dict[str, float] | None = None,
    ) -> None:
        if self.cancelled.is_set():
            raise SearchCancelled
        started = perf_counter()
        area_json = json.dumps(area, allow_nan=False, separators=(",", ":"))
        if measurements is not None:
            measurements["serialization"] = perf_counter() - started
        self.signals.areaReady.emit(
            self.request_id, method, area_json, measurements or {}
        )


class _SchoolMetricsSignals(QObject):
    completed = Signal(int, str, str, float, float)
    shapeReady = Signal(int, str, str)
    failed = Signal(int, str, str, str)
    finished = Signal(int)


class SchoolMetricsJob(QRunnable):
    def __init__(
        self,
        request_id: int,
        school_id: str,
        origin: tuple[float, float],
        destination: tuple[float, float],
        methods: tuple[str, ...],
        transport: str,
        speed: float,
        graph: Path,
        cache: RoadActorCache,
    ):
        super().__init__()
        self.request_id = request_id
        self.school_id = school_id
        self.origin = origin
        self.destination = destination
        self.methods = methods
        self.transport = transport
        self.speed = speed
        self.graph = graph
        self.cache = cache
        self.cancelled = threading.Event()
        self.signals = _SchoolMetricsSignals()

    def _emit_road_shape(self) -> None:
        # El trazado es opcional: si falla, el mapa dibuja la línea recta.
        try:
            shape = road_route_shape(
                self.graph,
                self.origin,
                self.destination,
                self.transport,
                self.cancelled.is_set,
                cache=self.cache,
            )
        except SearchCancelled:
            raise
        except Exception:
            LOGGER.warning(
                "No se pudo obtener el trazado de la ruta vial.", exc_info=True
            )
            return
        self.signals.shapeReady.emit(self.request_id, self.school_id, json.dumps(shape))

    def run(self):
        timer = TaskTimer("Calcular ruta al colegio")
        failed = False
        try:
            calculator = CalculateSchoolTravel(straight_line_seconds)
            for method in self.methods:
                try:
                    if self.cancelled.is_set():
                        raise SearchCancelled
                    if method == "straight":
                        distance_km, seconds = calculator.straight(
                            self.origin, self.destination, self.speed
                        )
                    else:
                        distance_km, seconds = calculator.road(
                            self.origin,
                            self.destination,
                            self.transport,
                            self.cancelled.is_set,
                            lambda origin, destination, transport, cancelled: (
                                road_metrics(
                                    self.graph,
                                    origin,
                                    destination,
                                    transport,
                                    cancelled,
                                    cache=self.cache,
                                )
                            ),
                        )
                    if self.cancelled.is_set():
                        raise SearchCancelled
                    self.signals.completed.emit(
                        self.request_id, self.school_id, method, distance_km, seconds
                    )
                    if method == "road":
                        self._emit_road_shape()
                except SearchCancelled:
                    raise
                except Exception as error:
                    failed = True
                    LOGGER.exception(
                        "Could not calculate the selected school's %s travel metrics.",
                        method,
                    )
                    self.signals.failed.emit(
                        self.request_id, self.school_id, method, str(error)
                    )
        except SearchCancelled:
            timer.finish("Cancelada")
        except Exception:
            timer.finish("Fallida")
            raise
        else:
            timer.finish("Fallida" if failed else "Completada")
        finally:
            self.signals.finished.emit(self.request_id)


class _DistrictMetricsSignals(QObject):
    completed = Signal(int, object)
    failed = Signal(int, str)
    finished = Signal(int)


class DistrictMetricsJob(QRunnable):
    def __init__(
        self,
        request_id: int,
        origin: tuple[float, float],
        destinations: tuple[tuple[str, tuple[float, float]], ...],
        transport: str,
        speed: float,
        graph: Path,
        cache: RoadActorCache,
        road_error: str,
    ):
        super().__init__()
        self.request_id = request_id
        self.origin = origin
        self.destinations = destinations
        self.transport = transport
        self.speed = speed
        self.graph = graph
        self.cache = cache
        self.road_error = road_error
        self.cancelled = threading.Event()
        self.signals = _DistrictMetricsSignals()

    def run(self):
        timer = TaskTimer("Calcular rutas a distritos")
        failed = bool(self.road_error)
        metrics: dict[str, dict[str, dict[str, float | str]]] = {}
        try:
            calculator = CalculateSchoolTravel(straight_line_seconds)
            for code, destination in self.destinations:
                if self.cancelled.is_set():
                    raise SearchCancelled
                straight: dict[str, float | str]
                try:
                    distance_km, seconds = calculator.straight(
                        self.origin, destination, self.speed
                    )
                    straight = {
                        "state": "ready",
                        "distanceKm": distance_km,
                        "seconds": seconds,
                    }
                except Exception as error:
                    failed = True
                    LOGGER.exception(
                        "Could not calculate straight-line metrics for district %s.",
                        code,
                    )
                    straight = {"state": "error", "error": str(error)}
                road: dict[str, float | str]
                if self.road_error:
                    road = {"state": "error", "error": self.road_error}
                else:
                    road = {"state": "loading"}
                metrics[code] = {
                    "straight": straight,
                    "road": road,
                }

            if not self.road_error:
                try:
                    road_results = road_metrics_many(
                        self.graph,
                        self.origin,
                        [destination for _, destination in self.destinations],
                        self.transport,
                        self.cancelled.is_set,
                        cache=self.cache,
                    )
                    if len(road_results) != len(self.destinations):
                        raise ValueError(
                            "El motor devolvió una cantidad incompleta de rutas."
                        )
                except SearchCancelled:
                    raise
                except Exception as error:
                    failed = True
                    LOGGER.exception("Could not calculate district road metrics.")
                    for code, _ in self.destinations:
                        metrics[code]["road"] = {
                            "state": "error",
                            "error": str(error),
                        }
                else:
                    for (code, _), route in zip(
                        self.destinations, road_results, strict=True
                    ):
                        if route is None:
                            failed = True
                        metrics[code]["road"] = (
                            {
                                "state": "error",
                                "error": "No se encontró una ruta vial hasta el distrito.",
                            }
                            if route is None
                            else {
                                "state": "ready",
                                "distanceKm": route[0],
                                "seconds": route[1],
                            }
                        )
            if self.cancelled.is_set():
                raise SearchCancelled
            self.signals.completed.emit(self.request_id, metrics)
        except SearchCancelled:
            timer.finish("Cancelada")
        except Exception as error:
            timer.finish("Fallida")
            LOGGER.exception("Could not calculate travel metrics for districts.")
            self.signals.failed.emit(self.request_id, str(error))
        else:
            timer.finish("Fallida" if failed else "Completada")
        finally:
            self.signals.finished.emit(self.request_id)
