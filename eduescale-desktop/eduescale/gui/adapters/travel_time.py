import json
import math
from pathlib import Path

from PySide6.QtCore import Property, QObject, QThreadPool, Signal, Slot

from eduescale.domain.travel_time import (
    road_extent_circle,
    straight_line_area,
    straight_line_seconds,
)
from eduescale.gui.adapters import travel_jobs
from eduescale.gui.adapters.road_graph import RoadGraphManager
from eduescale.infrastructure.routing.roads import (
    MAX_ROAD_AREA_MINUTES,
    RoadActorCache,
    download_graph,
    road_area,
    road_metrics,
    road_metrics_many,
)

__all__ = [
    "MAX_ROAD_AREA_MINUTES",
    "RoadActorCache",
    "RoadGraphManager",
    "TravelTimeController",
    "TravelTimes",
    "download_graph",
    "road_area",
    "road_extent_circle",
    "road_metrics",
    "road_metrics_many",
    "straight_line_area",
    "straight_line_seconds",
]


class TravelTimeController(QObject):
    stateChanged = Signal()
    areaReady = Signal(int, str, str)
    areaCleared = Signal()

    def __init__(self, graph: RoadGraphManager, parent: QObject | None = None):
        super().__init__(parent)
        self._graph = graph
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._pool.setExpiryTimeout(-1)
        self._road_cache = RoadActorCache()
        self._jobs: dict[int, travel_jobs.TravelJob] = {}
        self._request_id = 0
        self._busy = False
        self._status = ""
        self._has_area = False
        self._timings: dict[str, float | str] = {}
        self._school_metrics_pool = QThreadPool(self)
        self._school_metrics_pool.setMaxThreadCount(1)
        self._school_metrics_pool.setExpiryTimeout(-1)
        self._school_metrics_cache = RoadActorCache()
        self._school_metrics_jobs: dict[int, travel_jobs.SchoolMetricsJob] = {}
        self._school_metrics_request_id = 0
        self._school_metrics_school_id = ""
        self._school_metrics: dict[str, dict[str, float | str]] = {}
        self._school_metrics_error = ""
        self._district_metrics_pool = QThreadPool(self)
        self._district_metrics_pool.setMaxThreadCount(1)
        self._district_metrics_pool.setExpiryTimeout(-1)
        self._district_metrics_cache = RoadActorCache()
        self._district_metrics_jobs: dict[int, travel_jobs.DistrictMetricsJob] = {}
        self._district_metrics_request_id = 0
        self._district_metrics: dict[str, dict[str, dict[str, float | str]]] = {}
        self._district_metrics_busy = False
        self._district_metrics_error = ""

    @Property(QObject, constant=True)
    def roadGraph(self) -> QObject:
        return self._graph

    @Property(int, constant=True)
    def maxRoadAreaMinutes(self) -> int:
        return MAX_ROAD_AREA_MINUTES

    @Property(bool, notify=stateChanged)
    def busy(self) -> bool:
        return self._busy

    @Property(str, notify=stateChanged)
    def status(self) -> str:
        return self._status

    @Property(bool, notify=stateChanged)
    def hasArea(self) -> bool:
        return self._has_area

    @Property(dict, notify=stateChanged)
    def timings(self) -> dict[str, float | str]:
        return self._timings

    @Property(str, notify=stateChanged)
    def schoolMetricsSchoolId(self) -> str:
        return self._school_metrics_school_id

    @Property(dict, notify=stateChanged)
    def schoolMetrics(self) -> dict[str, dict[str, float | str]]:
        return self._school_metrics

    @Property(str, notify=stateChanged)
    def schoolMetricsError(self) -> str:
        return self._school_metrics_error

    @Property(dict, notify=stateChanged)
    def districtMetrics(self) -> dict[str, dict[str, dict[str, float | str]]]:
        return self._district_metrics

    @Property(bool, notify=stateChanged)
    def districtMetricsBusy(self) -> bool:
        return self._district_metrics_busy

    @Property(str, notify=stateChanged)
    def districtMetricsError(self) -> str:
        return self._district_metrics_error

    @Slot()
    def invalidate(self) -> None:
        had_area = self._has_area
        self._request_id += 1
        for job in self._jobs.values():
            job.cancelled.set()
        self._busy = False
        self._status = ""
        self._has_area = False
        self._timings = {}
        if had_area:
            self.areaCleared.emit()
        self.stateChanged.emit()

    @Slot(float, float, int, str, str, int)
    @Slot(float, float, int, str, str, int, bool)
    def calculate(
        self,
        latitude: float,
        longitude: float,
        minutes: int,
        method: str,
        transport: str,
        speed: int,
        bands: bool = False,
    ) -> None:
        self.invalidate()
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            self._status = "Selecciona un punto de partida válido."
        elif minutes <= 0 or speed <= 0 or method not in {"straight", "road", "both"}:
            self._status = "Revisa el tiempo y la velocidad."
        elif transport not in {"auto", "pedestrian"}:
            self._status = "Selecciona un medio de transporte válido."
        elif method in {"road", "both"} and not self._graph.supported:
            self._status = "Las rutas por carretera requieren Python 3.12 o superior."
        elif method in {"road", "both"} and not self._graph.available:
            self._status = "Descarga primero la red vial de Perú."
        elif method in {"road", "both"} and minutes > MAX_ROAD_AREA_MINUTES:
            self._status = "El área por carretera admite como máximo 120 minutos."
        else:
            job = travel_jobs.TravelJob(
                self._request_id,
                (latitude, longitude),
                minutes * 60,
                method,
                transport,
                speed,
                self._graph.path,
                self._road_cache,
                bands,
            )
            job.signals.areaReady.connect(self._area_ready)
            job.signals.completed.connect(self._completed)
            job.signals.failed.connect(self._failed)
            job.signals.finished.connect(self._finished)
            self._jobs[job.request_id] = job
            self._busy = True
            self._status = "Calculando área de alcance..."
            self._pool.start(job)
        self.stateChanged.emit()

    @Slot(int, str, str, object)
    def _area_ready(
        self,
        request_id: int,
        method: str,
        area_json: str,
        measurements: dict[str, float],
    ) -> None:
        if request_id == self._request_id:
            self._has_area = True
            self._timings = dict(measurements)
            self._status = "Área de alcance calculada."
            self.areaReady.emit(request_id, method, area_json)
            self.stateChanged.emit()

    @Slot(int, float, str)
    def reportAreaRendering(self, request_id: int, seconds: float, error: str) -> None:
        if request_id != self._request_id or not self._has_area:
            return
        if error:
            self._timings.pop("rendering", None)
            self._timings["renderError"] = error
        elif math.isfinite(seconds) and seconds >= 0:
            self._timings.pop("renderError", None)
            self._timings["rendering"] = seconds
        else:
            self._timings.pop("rendering", None)
            self._timings["renderError"] = "La duración del dibujo no es válida."
        self.stateChanged.emit()

    @Slot(int)
    def _completed(self, request_id: int) -> None:
        if request_id == self._request_id:
            self._busy = False
            self.stateChanged.emit()

    @Slot(int, str)
    def _failed(self, request_id: int, error: str) -> None:
        if request_id == self._request_id:
            self._busy = False
            self._status = f"No se pudo calcular el área de alcance: {error}"
            self.stateChanged.emit()

    @Slot(int)
    def _finished(self, request_id: int) -> None:
        self._jobs.pop(request_id, None)

    @Slot(str, float, float, float, float, str, str, int)
    def calculateSchoolDistanceTime(
        self,
        school_id: str,
        origin_latitude: float,
        origin_longitude: float,
        school_latitude: float,
        school_longitude: float,
        method: str,
        transport: str,
        speed: int,
    ) -> None:
        self.clearSchoolMetrics()
        self._school_metrics_school_id = school_id
        if not school_id:
            self._set_school_metrics_error("El colegio seleccionado no es válido.")
        elif not all(
            math.isfinite(value)
            for value in (
                origin_latitude,
                origin_longitude,
                school_latitude,
                school_longitude,
            )
        ) or not (
            -90 <= origin_latitude <= 90
            and -180 <= origin_longitude <= 180
            and -90 <= school_latitude <= 90
            and -180 <= school_longitude <= 180
        ):
            self._set_school_metrics_error(
                "El origen o el colegio no tiene coordenadas válidas."
            )
        elif method not in {"straight", "road", "both"} or speed <= 0:
            self._set_school_metrics_error("Revisa el método y la velocidad.")
        elif transport not in {"auto", "pedestrian"}:
            self._set_school_metrics_error("Selecciona un medio de transporte válido.")
        else:
            self._school_metrics_request_id += 1
            request_id = self._school_metrics_request_id
            methods = ("straight", "road") if method == "both" else (method,)
            runnable_methods = []
            for selected_method in methods:
                if selected_method == "road" and not self._graph.supported:
                    self._school_metrics[selected_method] = {
                        "state": "error",
                        "error": "Las rutas por carretera requieren Python 3.12 o superior.",
                    }
                elif selected_method == "road" and not self._graph.available:
                    self._school_metrics[selected_method] = {
                        "state": "error",
                        "error": "Descarga primero la red vial de Perú.",
                    }
                else:
                    self._school_metrics[selected_method] = {"state": "loading"}
                    runnable_methods.append(selected_method)
            if not runnable_methods:
                self.stateChanged.emit()
                return
            job = travel_jobs.SchoolMetricsJob(
                request_id,
                school_id,
                (origin_latitude, origin_longitude),
                (school_latitude, school_longitude),
                tuple(runnable_methods),
                transport,
                speed,
                self._graph.path,
                self._school_metrics_cache,
            )
            job.signals.completed.connect(self._school_metrics_completed)
            job.signals.shapeReady.connect(self._school_route_shape_ready)
            job.signals.failed.connect(self._school_metrics_failed)
            job.signals.finished.connect(self._school_metrics_finished)
            self._school_metrics_jobs[request_id] = job
            self._school_metrics_pool.start(job)
        self.stateChanged.emit()

    @Slot()
    def clearSchoolMetrics(self) -> None:
        self._school_metrics_request_id += 1
        for job in self._school_metrics_jobs.values():
            job.cancelled.set()
        self._school_metrics_school_id = ""
        self._school_metrics = {}
        self._school_metrics_error = ""
        self.stateChanged.emit()

    def _set_school_metrics_error(self, error: str) -> None:
        self._school_metrics_error = error

    @Slot(int, str, str, float, float)
    def _school_metrics_completed(
        self,
        request_id: int,
        school_id: str,
        method: str,
        distance_km: float,
        seconds: float,
    ) -> None:
        if (
            request_id == self._school_metrics_request_id
            and school_id == self._school_metrics_school_id
        ):
            self._school_metrics[method] = {
                "state": "ready",
                "distanceKm": distance_km,
                "seconds": seconds,
            }
            self.stateChanged.emit()

    @Slot(int, str, str)
    def _school_route_shape_ready(
        self, request_id: int, school_id: str, shape_json: str
    ) -> None:
        road = self._school_metrics.get("road")
        if (
            request_id == self._school_metrics_request_id
            and school_id == self._school_metrics_school_id
            and road is not None
            and road.get("state") == "ready"
        ):
            road["shape"] = shape_json
            self.stateChanged.emit()

    @Slot(int, str, str, str)
    def _school_metrics_failed(
        self, request_id: int, school_id: str, method: str, error: str
    ) -> None:
        if (
            request_id == self._school_metrics_request_id
            and school_id == self._school_metrics_school_id
        ):
            self._school_metrics[method] = {"state": "error", "error": error}
            self.stateChanged.emit()

    @Slot(int)
    def _school_metrics_finished(self, request_id: int) -> None:
        self._school_metrics_jobs.pop(request_id, None)

    @Slot(str, float, float, str, int)
    def calculateDistrictDistanceTimes(
        self,
        destinations_json: str,
        origin_latitude: float,
        origin_longitude: float,
        transport: str,
        speed: int,
    ) -> None:
        self.cancelDistrictMetrics()
        if not all(
            math.isfinite(value) for value in (origin_latitude, origin_longitude)
        ) or not (-90 <= origin_latitude <= 90 and -180 <= origin_longitude <= 180):
            self._set_district_metrics_error("El origen no tiene coordenadas válidas.")
            return
        if transport not in {"auto", "pedestrian"} or speed <= 0:
            self._set_district_metrics_error(
                "Revisa el medio de transporte y la velocidad."
            )
            return
        try:
            raw_destinations = json.loads(destinations_json)
        except json.JSONDecodeError:
            self._set_district_metrics_error("La lista de destinos no es válida.")
            return
        if not isinstance(raw_destinations, list) or not raw_destinations:
            self._set_district_metrics_error("No hay destinos para calcular.")
            return

        destinations = []
        seen_codes = set()
        for item in raw_destinations:
            if not isinstance(item, dict):
                self._set_district_metrics_error("Uno de los distritos no es válido.")
                return
            code = item.get("code")
            latitude = item.get("latitude")
            longitude = item.get("longitude")
            if (
                not isinstance(code, str)
                or len(code) != 6
                or not code.isdigit()
                or isinstance(latitude, bool)
                or not isinstance(latitude, (int, float))
                or isinstance(longitude, bool)
                or not isinstance(longitude, (int, float))
                or not math.isfinite(latitude)
                or not math.isfinite(longitude)
                or not (-90 <= latitude <= 90 and -180 <= longitude <= 180)
            ):
                self._set_district_metrics_error(
                    "Uno de los distritos no tiene un punto representativo válido."
                )
                return
            if code not in seen_codes:
                seen_codes.add(code)
                destinations.append((code, (latitude, longitude)))
        if not destinations:
            self._set_district_metrics_error("No hay distritos para calcular.")
            return

        road_error = ""
        if not self._graph.supported:
            road_error = "Las rutas por carretera requieren Python 3.12 o superior."
        elif not self._graph.available:
            road_error = "Descarga primero la red vial de Perú."
        self._district_metrics = {
            code: {
                "straight": {"state": "loading"},
                "road": (
                    {"state": "error", "error": road_error}
                    if road_error
                    else {"state": "loading"}
                ),
            }
            for code, _ in destinations
        }
        self._district_metrics_busy = True
        self._district_metrics_error = ""
        job = travel_jobs.DistrictMetricsJob(
            self._district_metrics_request_id,
            (origin_latitude, origin_longitude),
            tuple(destinations),
            transport,
            speed,
            self._graph.path,
            self._district_metrics_cache,
            road_error,
        )
        job.signals.completed.connect(self._district_metrics_completed)
        job.signals.failed.connect(self._district_metrics_failed)
        job.signals.finished.connect(self._district_metrics_finished)
        self._district_metrics_jobs[job.request_id] = job
        self.stateChanged.emit()
        self._district_metrics_pool.start(job)

    @Slot()
    def cancelDistrictMetrics(self) -> None:
        self._district_metrics_request_id += 1
        for job in self._district_metrics_jobs.values():
            job.cancelled.set()
        self._district_metrics = {}
        self._district_metrics_busy = False
        self._district_metrics_error = ""
        self.stateChanged.emit()

    def _set_district_metrics_error(self, error: str) -> None:
        self._district_metrics_error = error
        self.stateChanged.emit()

    @Slot(int, object)
    def _district_metrics_completed(
        self, request_id: int, metrics: dict[str, dict[str, dict[str, float | str]]]
    ) -> None:
        if request_id != self._district_metrics_request_id:
            return
        self._district_metrics = metrics
        self._district_metrics_busy = False
        self._district_metrics_error = ""
        self.stateChanged.emit()

    @Slot(int, str)
    def _district_metrics_failed(self, request_id: int, error: str) -> None:
        if request_id != self._district_metrics_request_id:
            return
        self._district_metrics = {}
        self._district_metrics_busy = False
        self._district_metrics_error = error
        self.stateChanged.emit()

    @Slot(int)
    def _district_metrics_finished(self, request_id: int) -> None:
        self._district_metrics_jobs.pop(request_id, None)

    def shutdown(self) -> None:
        self.invalidate()
        self.cancelDistrictMetrics()
        self._pool.waitForDone()
        self._school_metrics_pool.waitForDone()
        self._district_metrics_pool.waitForDone()
        self._jobs.clear()
        self._school_metrics_jobs.clear()
        self._district_metrics_jobs.clear()


class TravelTimes(QObject):
    def __init__(
        self,
        data_directory: Path,
        parent: QObject | None = None,
        *,
        offline: bool = False,
    ):
        super().__init__(parent)
        self._graph = RoadGraphManager(data_directory, self, offline=offline)
        self._offline = TravelTimeController(self._graph, self)
        self._results = TravelTimeController(self._graph, self)

    @Property(QObject, constant=True)
    def offline(self) -> TravelTimeController:
        return self._offline

    @Property(QObject, constant=True)
    def results(self) -> TravelTimeController:
        return self._results

    @property
    def graph(self) -> RoadGraphManager:
        return self._graph

    @property
    def offline_controller(self) -> TravelTimeController:
        return self._offline

    @property
    def results_controller(self) -> TravelTimeController:
        return self._results

    def shutdown(self) -> None:
        self._offline.shutdown()
        self._results.shutdown()
        self._graph.shutdown()
