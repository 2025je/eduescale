import json
import logging
import math
import sys
import threading
from pathlib import Path
from time import perf_counter

from PySide6.QtCore import Property, QObject, QRunnable, QThreadPool, Signal, Slot

from eduescale.application.errors import SearchCancelled
from eduescale.domain.travel_time import (
    road_extent_circle,
    straight_line_area,
    straight_line_seconds,
)
from eduescale.infrastructure.routing.roads import (
    MAX_ROAD_AREA_MINUTES,
    RoadActorCache,
    download_graph,
    road_area,
    road_metrics,
    road_metrics_many,
)

LOGGER = logging.getLogger(__name__)


class _DownloadSignals(QObject):
    progress = Signal(int, int)
    completed = Signal()
    failed = Signal(str)
    finished = Signal()


class _DownloadJob(QRunnable):
    def __init__(self, path: Path):
        super().__init__()
        self.path = path
        self.cancelled = threading.Event()
        self.signals = _DownloadSignals()
        self._last_progress = 0

    def run(self):
        try:
            download_graph(self.path, self.cancelled.is_set, self._progress)
        except SearchCancelled:
            pass
        except Exception as error:
            LOGGER.exception("Could not download the offline road graph.")
            self.signals.failed.emit(str(error))
        else:
            self.signals.completed.emit()
        finally:
            self.signals.finished.emit()

    def _progress(self, received: int, total: int) -> None:
        if received - self._last_progress >= 1024 * 1024 or received == total:
            self._last_progress = received
            self.signals.progress.emit(received, total)


class RoadGraphManager(QObject):
    stateChanged = Signal()

    def __init__(self, data_directory: Path, parent: QObject | None = None):
        super().__init__(parent)
        self.path = data_directory / "routing" / "peru.tar"
        self._pool = QThreadPool(self)
        self._job: _DownloadJob | None = None
        self._busy = False
        self._progress = 0
        self._total = 0
        self._error = ""

    @Property(bool, constant=True)
    def supported(self) -> bool:
        return sys.version_info >= (3, 12)

    @Property(bool, notify=stateChanged)
    def available(self) -> bool:
        return self.path.is_file()

    @Property(bool, notify=stateChanged)
    def busy(self) -> bool:
        return self._busy

    @Property(float, notify=stateChanged)
    def progress(self) -> float:
        return self._progress / self._total if self._total else 0

    @Property(str, notify=stateChanged)
    def error(self) -> str:
        return self._error

    @Slot()
    def download(self) -> None:
        if self._busy:
            return
        if not self.supported:
            self._error = "Las rutas por carretera requieren Python 3.12 o superior."
            self.stateChanged.emit()
            return
        job = _DownloadJob(self.path)
        job.signals.progress.connect(self._set_progress)
        job.signals.completed.connect(self._completed)
        job.signals.failed.connect(self._failed)
        job.signals.finished.connect(self._finished)
        self._job = job
        self._busy = True
        self._progress = 0
        self._total = 0
        self._error = ""
        self.stateChanged.emit()
        self._pool.start(job)

    @Slot(int, int)
    def _set_progress(self, received: int, total: int) -> None:
        self._progress = received
        self._total = total
        self.stateChanged.emit()

    @Slot()
    def _completed(self) -> None:
        self.stateChanged.emit()

    @Slot(str)
    def _failed(self, error: str) -> None:
        self._error = error
        self.stateChanged.emit()

    @Slot()
    def _finished(self) -> None:
        self._job = None
        self._busy = False
        self.stateChanged.emit()

    def shutdown(self) -> None:
        if self._job is not None:
            self._job.cancelled.set()
        self._pool.waitForDone()
        self._job = None


class _TravelSignals(QObject):
    areaReady = Signal(int, str, str, object)
    completed = Signal(int)
    failed = Signal(int, str)
    finished = Signal(int)


class _TravelJob(QRunnable):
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
        self.queued_at = perf_counter()
        self.cancelled = threading.Event()
        self.signals = _TravelSignals()

    def run(self):
        try:
            if self.cancelled.is_set():
                raise SearchCancelled
            if self.method in {"straight", "both"}:
                area = straight_line_area(self.origin, self.seconds, self.speed)
                self._publish_area("straight", area)
            if self.method in {"road", "both"}:
                measurements: dict[str, float] = {
                    "queue": perf_counter() - self.queued_at
                }

                def record_road_timings(preparation: float, calculation: float) -> None:
                    measurements["preparation"] = preparation
                    measurements["calculation"] = calculation

                area = road_area(
                    self.graph,
                    self.origin,
                    int(self.seconds / 60),
                    self.transport,
                    self.cancelled.is_set,
                    cache=self.cache,
                    timings=record_road_timings,
                )
                circle = road_extent_circle(self.origin, area)
                self._publish_area("road-circle", circle)
                self._publish_area("road", area, measurements)
            if self.cancelled.is_set():
                raise SearchCancelled
            self.signals.completed.emit(self.request_id)
        except SearchCancelled:
            pass
        except Exception as error:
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
    failed = Signal(int, str, str, str)
    finished = Signal(int)


class _SchoolMetricsJob(QRunnable):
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

    def run(self):
        try:
            for method in self.methods:
                try:
                    if self.cancelled.is_set():
                        raise SearchCancelled
                    if method == "straight":
                        seconds = straight_line_seconds(
                            self.origin, self.destination, self.speed
                        )
                        distance_km = seconds * self.speed / 3600
                    else:
                        distance_km, seconds = road_metrics(
                            self.graph,
                            self.origin,
                            self.destination,
                            self.transport,
                            self.cancelled.is_set,
                            cache=self.cache,
                        )
                    if self.cancelled.is_set():
                        raise SearchCancelled
                    self.signals.completed.emit(
                        self.request_id, self.school_id, method, distance_km, seconds
                    )
                except SearchCancelled:
                    raise
                except Exception as error:
                    LOGGER.exception(
                        "Could not calculate the selected school's %s travel metrics.",
                        method,
                    )
                    self.signals.failed.emit(
                        self.request_id, self.school_id, method, str(error)
                    )
        except SearchCancelled:
            pass
        finally:
            self.signals.finished.emit(self.request_id)


class _DistrictMetricsSignals(QObject):
    completed = Signal(int, object)
    failed = Signal(int, str)
    finished = Signal(int)


class _DistrictMetricsJob(QRunnable):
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
        metrics: dict[str, dict[str, dict[str, float | str]]] = {}
        try:
            for code, destination in self.destinations:
                if self.cancelled.is_set():
                    raise SearchCancelled
                straight: dict[str, float | str]
                try:
                    seconds = straight_line_seconds(
                        self.origin, destination, self.speed
                    )
                    distance_km = seconds * self.speed / 3600
                    straight = {
                        "state": "ready",
                        "distanceKm": distance_km,
                        "seconds": seconds,
                    }
                except Exception as error:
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
            pass
        except Exception as error:
            LOGGER.exception("Could not calculate travel metrics for districts.")
            self.signals.failed.emit(self.request_id, str(error))
        finally:
            self.signals.finished.emit(self.request_id)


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
        self._jobs: dict[int, _TravelJob] = {}
        self._request_id = 0
        self._busy = False
        self._status = ""
        self._has_area = False
        self._timings: dict[str, float | str] = {}
        self._school_metrics_pool = QThreadPool(self)
        self._school_metrics_pool.setMaxThreadCount(1)
        self._school_metrics_pool.setExpiryTimeout(-1)
        self._school_metrics_cache = RoadActorCache()
        self._school_metrics_jobs: dict[int, _SchoolMetricsJob] = {}
        self._school_metrics_request_id = 0
        self._school_metrics_school_id = ""
        self._school_metrics: dict[str, dict[str, float | str]] = {}
        self._school_metrics_error = ""
        self._district_metrics_pool = QThreadPool(self)
        self._district_metrics_pool.setMaxThreadCount(1)
        self._district_metrics_pool.setExpiryTimeout(-1)
        self._district_metrics_cache = RoadActorCache()
        self._district_metrics_jobs: dict[int, _DistrictMetricsJob] = {}
        self._district_metrics_request_id = 0
        self._district_metrics_job: _DistrictMetricsJob | None = None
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
    def calculate(
        self,
        latitude: float,
        longitude: float,
        minutes: int,
        method: str,
        transport: str,
        speed: int,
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
            job = _TravelJob(
                self._request_id,
                (latitude, longitude),
                minutes * 60,
                method,
                transport,
                speed,
                self._graph.path,
                self._road_cache,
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
            job = _SchoolMetricsJob(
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
        job = _DistrictMetricsJob(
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
        self._district_metrics_job = job
        self._district_metrics_jobs[job.request_id] = job
        self.stateChanged.emit()
        self._district_metrics_pool.start(job)

    @Slot()
    def cancelDistrictMetrics(self) -> None:
        self._district_metrics_request_id += 1
        for job in self._district_metrics_jobs.values():
            job.cancelled.set()
        self._district_metrics_job = None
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
        if request_id == self._district_metrics_request_id:
            self._district_metrics_job = None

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
    def __init__(self, data_directory: Path, parent: QObject | None = None):
        super().__init__(parent)
        self._graph = RoadGraphManager(data_directory, self)
        self._offline = TravelTimeController(self._graph, self)
        self._results = TravelTimeController(self._graph, self)

    @Property(QObject, constant=True)
    def offline(self) -> TravelTimeController:
        return self._offline

    @Property(QObject, constant=True)
    def results(self) -> TravelTimeController:
        return self._results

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
