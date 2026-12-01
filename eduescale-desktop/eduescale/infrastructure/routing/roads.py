import ctypes
import hashlib
import math
import os
import re
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from time import perf_counter
from typing import Any

import requests

from eduescale.application.errors import SearchCancelled

ROAD_RELEASE = "https://github.com/2025je/eduescale/releases/download/vial-peru"
MAX_ROAD_AREA_MINUTES = 120


class RoadActorCache:
    """Keep an actor confined to the controller's single worker thread."""

    def __init__(self) -> None:
        self._key: tuple[Path, str, int, int, int] | None = None
        self._actor: Any = None

    def actor(self, graph: Path, transport: str) -> Any:
        stat = graph.stat()
        key = (graph, transport, stat.st_mtime_ns, stat.st_size, stat.st_ino)
        if self._key != key:
            self._actor = _road_actor(graph, transport)
            self._key = key
        return self._actor


def download_graph(
    graph: Path, cancelled: Callable[[], bool], progress: Callable[[int, int], None]
) -> None:
    graph.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(f"{ROAD_RELEASE}/peru.tar.sha256", timeout=30) as response:
        response.raise_for_status()
        parts = response.text.split()
    if not parts:
        raise ValueError("El checksum de la red vial está vacío.")
    checksum = parts[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise ValueError("El checksum de la red vial no es válido.")

    with tempfile.NamedTemporaryFile(
        prefix=".peru-", suffix=".part", dir=graph.parent, delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)
    try:
        digest = hashlib.sha256()
        received = 0
        with requests.get(
            f"{ROAD_RELEASE}/peru.tar", stream=True, timeout=30
        ) as response:
            response.raise_for_status()
            total = int(response.headers.get("Content-Length", "0"))
            with temporary_path.open("wb") as target:
                for chunk in response.iter_content(chunk_size=64 * 1024):
                    if cancelled():
                        raise SearchCancelled
                    if chunk:
                        target.write(chunk)
                        digest.update(chunk)
                        received += len(chunk)
                        progress(received, total)
                target.flush()
                os.fsync(target.fileno())
        if cancelled():
            raise SearchCancelled
        if (
            not received
            or (total and received != total)
            or digest.hexdigest() != checksum
        ):
            raise ValueError("La descarga de la red vial está incompleta o dañada.")
        os.replace(temporary_path, graph)
    finally:
        temporary_path.unlink(missing_ok=True)


def _native_path(path: Path) -> str:
    if sys.platform != "win32":
        return str(path)
    buffer = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
    if not length or length >= len(buffer):
        raise OSError("No se pudo acceder al archivo de carreteras en Windows.")
    if not buffer.value.isascii():
        raise OSError(
            "El motor de rutas no puede abrir esta ruta de Windows. "
            "Se necesita una carpeta de datos con una ruta compatible."
        )
    return buffer.value


def _road_actor(graph: Path, transport: str):
    if sys.version_info < (3, 12):
        raise RuntimeError("Las rutas por carretera requieren Python 3.12 o superior.")
    if transport not in {"auto", "pedestrian"}:
        raise ValueError("El medio de transporte no es válido.")
    if not graph.is_file():
        raise FileNotFoundError("Descarga primero la red vial de Perú.")

    from valhalla import Actor, get_config  # type: ignore[import-untyped]

    native_path = _native_path(graph)
    config = get_config(tile_extract=graph, tile_dir="")
    config["mjolnir"]["tile_extract"] = native_path
    config["mjolnir"]["traffic_extract"] = ""
    config["loki"]["service_defaults"]["search_cutoff"] = 35_000
    config["service_limits"][transport]["max_matrix_distance"] = 5_000_000
    return Actor(config)


def road_area(
    graph: Path,
    origin: tuple[float, float],
    minutes: int,
    transport: str,
    cancelled: Callable[[], bool],
    *,
    cache: RoadActorCache | None = None,
    timings: Callable[[float, float], None] | None = None,
) -> dict[str, object]:
    if not 1 <= minutes <= MAX_ROAD_AREA_MINUTES:
        raise ValueError("El área por carretera admite entre 1 y 120 minutos.")
    if cancelled():
        raise SearchCancelled
    started = perf_counter()
    actor = cache.actor(graph, transport) if cache else _road_actor(graph, transport)
    prepared = perf_counter()
    response = actor.isochrone(
        {
            "locations": [{"lat": origin[0], "lon": origin[1]}],
            "costing": transport,
            "contours": [{"time": minutes}],
            "polygons": True,
            "denoise": 0,
            "generalize": 0,
        }
    )
    computed = perf_counter()
    if cancelled():
        raise SearchCancelled
    features = response.get("features") if isinstance(response, dict) else None
    if not isinstance(features, list) or not features:
        raise ValueError("El motor no devolvió un área de alcance válida.")
    filled_features = []
    for feature in features:
        if not isinstance(feature, dict) or not isinstance(
            feature.get("geometry"), dict
        ):
            raise TypeError("El motor no devolvió un área de alcance válida.")
        filled_features.append(
            {
                **feature,
                "geometry": _filled_polygon_geometry(feature["geometry"]),
            }
        )
    if timings is not None:
        timings(prepared - started, computed - prepared)
    return {"type": "FeatureCollection", "features": filled_features}


def _filled_polygon_geometry(geometry: dict[str, object]) -> dict[str, object]:
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if geometry_type == "Polygon":
        if (
            not isinstance(coordinates, list)
            or not coordinates
            or not isinstance(coordinates[0], list)
            or len(coordinates[0]) < 4
        ):
            raise ValueError("El motor no devolvió un área de alcance válida.")
        return {"type": "Polygon", "coordinates": [coordinates[0]]}
    if geometry_type == "MultiPolygon":
        if not isinstance(coordinates, list) or not coordinates:
            raise ValueError("El motor no devolvió un área de alcance válida.")
        polygons = []
        for polygon in coordinates:
            if (
                not isinstance(polygon, list)
                or not polygon
                or not isinstance(polygon[0], list)
                or len(polygon[0]) < 4
            ):
                raise ValueError("El motor no devolvió un área de alcance válida.")
            polygons.append([polygon[0]])
        return {"type": "MultiPolygon", "coordinates": polygons}
    raise ValueError("El motor no devolvió un área de alcance válida.")


def road_metrics(
    graph: Path,
    origin: tuple[float, float],
    destination: tuple[float, float],
    transport: str,
    cancelled: Callable[[], bool],
    *,
    cache: RoadActorCache | None = None,
) -> tuple[float, float]:
    actor = cache.actor(graph, transport) if cache else _road_actor(graph, transport)
    from valhalla import ValhallaError  # type: ignore[import-untyped]

    if cancelled():
        raise SearchCancelled
    source = {"lat": origin[0], "lon": origin[1]}
    try:
        response = actor.matrix(
            {
                "sources": [source],
                "targets": [{"lat": destination[0], "lon": destination[1]}],
                "costing": transport,
                "units": "kilometers",
            }
        )
    except ValhallaError as error:
        if error.code in {154, 170, 171}:
            raise ValueError(
                "No se encontró una ruta vial hasta el colegio."
            ) from error
        raise
    if cancelled():
        raise SearchCancelled
    rows = response.get("sources_to_targets")
    if (
        not isinstance(rows, list)
        or len(rows) != 1
        or not isinstance(rows[0], list)
        or len(rows[0]) != 1
        or not isinstance(rows[0][0], dict)
    ):
        raise ValueError("El motor devolvió una matriz de rutas incompleta.")
    result = rows[0][0]
    if result.get("from_index") != 0 or result.get("to_index") != 0:
        raise ValueError("El motor devolvió una matriz de rutas no válida.")
    values = []
    for key, label in (("distance", "distancia"), ("time", "tiempo")):
        value = result.get(key)
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(f"El motor devolvió una {label} no válida.")
        values.append(float(value))
    return values[0], values[1]


def road_metrics_many(
    graph: Path,
    origin: tuple[float, float],
    destinations: list[tuple[float, float]],
    transport: str,
    cancelled: Callable[[], bool],
    *,
    cache: RoadActorCache | None = None,
) -> list[tuple[float, float] | None]:
    if not destinations:
        return []
    actor = cache.actor(graph, transport) if cache else _road_actor(graph, transport)
    from valhalla import ValhallaError  # type: ignore[import-untyped]

    source = {"lat": origin[0], "lon": origin[1]}
    results: list[tuple[float, float] | None] = []
    for offset in range(0, len(destinations), 50):
        if cancelled():
            raise SearchCancelled
        batch = destinations[offset : offset + 50]
        try:
            response = actor.matrix(
                {
                    "sources": [source],
                    "targets": [
                        {"lat": latitude, "lon": longitude}
                        for latitude, longitude in batch
                    ],
                    "costing": transport,
                    "units": "kilometers",
                }
            )
        except ValhallaError as error:
            if error.code in {154, 170, 171}:
                results.extend([None] * len(batch))
                continue
            raise
        if cancelled():
            raise SearchCancelled
        rows = response.get("sources_to_targets")
        if (
            not isinstance(rows, list)
            or len(rows) != 1
            or not isinstance(rows[0], list)
            or len(rows[0]) != len(batch)
        ):
            raise ValueError("El motor devolvió una matriz de rutas incompleta.")
        for index, result in enumerate(rows[0]):
            if result is None or (
                isinstance(result, dict)
                and (result.get("error_code") or result.get("distance") is None)
            ):
                results.append(None)
                continue
            if (
                not isinstance(result, dict)
                or result.get("from_index") != 0
                or result.get("to_index") != index
            ):
                raise ValueError("El motor devolvió una matriz de rutas no válida.")
            values = []
            for key, label in (("distance", "distancia"), ("time", "tiempo")):
                value = result.get(key)
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    or value < 0
                ):
                    raise ValueError(f"El motor devolvió una {label} no válida.")
                values.append(float(value))
            results.append((values[0], values[1]))
    return results
