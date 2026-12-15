import ctypes
import hashlib
import json
import logging
import math
import os
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from time import perf_counter
from typing import Any

import requests
from tenacity import RetryCallState, Retrying, retry_if_exception, stop_after_attempt

from eduescale.application.errors import SearchCancelled
from eduescale.infrastructure.http_retry import retry_after_seconds

ROAD_RELEASE = "https://github.com/2025je/eduescale/releases/download/vial-peru"
MAX_ROAD_AREA_MINUTES = 120
DOWNLOAD_RETRIES = 3
DOWNLOAD_BACKOFF = 0.5
DOWNLOAD_BACKOFF_MAX = 8.0
DOWNLOAD_RETRY_AFTER_MAX = 30.0
LOGGER = logging.getLogger(__name__)


def _retryable_download_error(error: requests.RequestException) -> bool:
    response = error.response
    return isinstance(
        error,
        (
            requests.ConnectionError,
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
        ),
    ) or (
        isinstance(error, requests.HTTPError)
        and response is not None
        and (response.status_code == 429 or 500 <= response.status_code <= 599)
    )


def _download_retrying(
    cancelled: Callable[[], bool], status: Callable[[str], None] | None
) -> Retrying:
    def retry(error: BaseException) -> bool:
        if cancelled():
            raise SearchCancelled
        return isinstance(
            error, requests.RequestException
        ) and _retryable_download_error(error)

    def before_sleep(state: RetryCallState) -> None:
        assert state.outcome is not None
        error = state.outcome.exception()
        assert isinstance(error, requests.RequestException)
        _wait_for_download_retry(error, state.attempt_number - 1, cancelled, status)

    return Retrying(
        stop=stop_after_attempt(DOWNLOAD_RETRIES + 1),
        retry=retry_if_exception(retry),
        before_sleep=before_sleep,
        reraise=True,
    )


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


def _wait_for_download_retry(
    error: requests.RequestException,
    attempt: int,
    cancelled: Callable[[], bool],
    status: Callable[[str], None] | None,
) -> None:
    if cancelled():
        raise SearchCancelled
    response = error.response
    if not _retryable_download_error(error) or attempt >= DOWNLOAD_RETRIES:
        raise error
    delay = min(DOWNLOAD_BACKOFF * (2**attempt), DOWNLOAD_BACKOFF_MAX)
    if response is not None:
        retry_after = response.headers.get("Retry-After", "")
        try:
            server_delay = retry_after_seconds(retry_after, DOWNLOAD_RETRY_AFTER_MAX)
        except ValueError:
            LOGGER.warning("Invalid Retry-After header for road graph download.")
        else:
            if server_delay is not None:
                delay = max(delay, server_delay)
    message = (
        f"Error de descarga: {error}. "
        f"Reintentando ({attempt + 1}/{DOWNLOAD_RETRIES})..."
    )
    LOGGER.warning("%s", message)
    if status is not None:
        status(message)
    while delay > 0:
        if cancelled():
            raise SearchCancelled
        interval = min(delay, 0.1)
        time.sleep(interval)
        delay -= interval
    if cancelled():
        raise SearchCancelled


def _check_download_space(directory: Path, required: int) -> None:
    free = shutil.disk_usage(directory).free
    if free < required:
        raise OSError(
            "Espacio insuficiente para descargar la red vial: "
            f"se necesitan {required} bytes y hay {free} bytes disponibles."
        )


def _response_length(response: requests.Response) -> int | None:
    value = response.headers.get("Content-Length")
    if value is None:
        return None
    if not value.isascii() or not value.isdigit():
        raise ValueError("El tamaño de la descarga de la red vial no es válido.")
    return int(value)


def download_graph(
    graph: Path,
    cancelled: Callable[[], bool],
    progress: Callable[[int, int], None],
    status: Callable[[str], None] | None = None,
) -> None:
    graph.parent.mkdir(parents=True, exist_ok=True)
    for attempt in _download_retrying(cancelled, status):
        with attempt:
            if cancelled():
                raise SearchCancelled
            with requests.get(
                f"{ROAD_RELEASE}/peru.tar.sha256", timeout=30
            ) as response:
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
        total: int | None = None
        validator = ""
        with temporary_path.open("wb") as target:
            for attempt in _download_retrying(cancelled, status):
                with attempt:
                    if cancelled():
                        raise SearchCancelled
                    headers = {"Accept-Encoding": "identity"}
                    if received:
                        headers["Range"] = f"bytes={received}-"
                        if validator:
                            headers["If-Range"] = validator
                    try:
                        with requests.get(
                            f"{ROAD_RELEASE}/peru.tar",
                            headers=headers,
                            stream=True,
                            timeout=30,
                        ) as response:
                            response.raise_for_status()
                            encoding = response.headers.get(
                                "Content-Encoding", "identity"
                            )
                            if encoding.lower() != "identity":
                                raise ValueError(
                                    "La descarga de la red vial usa una codificación no compatible."
                                )
                            length = _response_length(response)
                            if received and response.status_code == 206:
                                content_range = response.headers.get(
                                    "Content-Range", ""
                                )
                                match = re.fullmatch(
                                    r"bytes (\d+)-(\d+)/(\d+)", content_range
                                )
                                if match is None:
                                    raise ValueError(
                                        "El rango de la descarga de la red vial no es válido."
                                    )
                                start, end, size = map(int, match.groups())
                                if (
                                    start != received
                                    or end != size - 1
                                    or start > end
                                    or (total is not None and size != total)
                                    or (length is not None and length != size - start)
                                ):
                                    raise ValueError(
                                        "El rango de la descarga de la red vial no coincide."
                                    )
                                total = size
                            elif response.status_code == 200:
                                if received:
                                    target.seek(0)
                                    target.truncate()
                                    digest = hashlib.sha256()
                                    received = 0
                                total = length
                                etag = response.headers.get("ETag", "")
                                validator = (
                                    etag
                                    if etag and not etag.startswith("W/")
                                    else response.headers.get("Last-Modified", "")
                                )
                            else:
                                raise ValueError(
                                    "La respuesta de la descarga de la red vial no es válida."
                                )
                            if total is not None:
                                _check_download_space(graph.parent, total - received)
                            else:
                                _check_download_space(graph.parent, 1)
                            if status is not None:
                                status("")
                            progress(received, total or 0)
                            for chunk in response.iter_content(chunk_size=64 * 1024):
                                if cancelled():
                                    raise SearchCancelled
                                if not chunk:
                                    continue
                                if total is not None and len(chunk) > total - received:
                                    raise ValueError(
                                        "La descarga de la red vial supera el tamaño indicado."
                                    )
                                if total is None:
                                    _check_download_space(graph.parent, len(chunk))
                                target.write(chunk)
                                digest.update(chunk)
                                received += len(chunk)
                                progress(received, total or 0)
                            if total is not None and received != total:
                                raise requests.ConnectionError(
                                    f"La descarga se interrumpió tras {received} de {total} bytes."
                                )
                        break
                    except requests.RequestException as error:
                        if total is not None and received == total and received:
                            if digest.hexdigest() != checksum:
                                raise ValueError(
                                    "La descarga de la red vial está incompleta o dañada."
                                ) from error
                            break
                        raise
            target.flush()
            os.fsync(target.fileno())
        if cancelled():
            raise SearchCancelled
        if (
            not received
            or (total is not None and received != total)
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


def road_tile(
    graph: Path, z: int, x: int, y: int, cache: RoadActorCache | None = None
) -> bytes:
    """Teselas vectoriales (capa ``edges``) de la red vial; vacío si no hay datos."""
    if not (0 <= z <= 22 and 0 <= x < 2**z and 0 <= y < 2**z):
        raise ValueError("La tesela solicitada no es válida.")
    actor = cache.actor(graph, "auto") if cache else _road_actor(graph, "auto")
    return bytes(actor.tile(json.dumps({"tile": {"z": z, "x": x, "y": y}})))


def road_area(
    graph: Path,
    origin: tuple[float, float],
    minutes: int,
    transport: str,
    cancelled: Callable[[], bool],
    *,
    cache: RoadActorCache | None = None,
    timings: Callable[[float, float], None] | None = None,
    bands: bool = False,
) -> dict[str, object]:
    if not 1 <= minutes <= MAX_ROAD_AREA_MINUTES:
        raise ValueError("El área por carretera admite entre 1 y 120 minutos.")
    if cancelled():
        raise SearchCancelled
    started = perf_counter()
    actor = cache.actor(graph, transport) if cache else _road_actor(graph, transport)
    prepared = perf_counter()
    contour_times = (
        [minutes * index / 4 for index in range(1, 5)] if bands else [minutes]
    )
    response = actor.isochrone(
        {
            "locations": [{"lat": origin[0], "lon": origin[1]}],
            "costing": transport,
            "contours": [{"time": time} for time in contour_times],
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
        filled = {
            **feature,
            "geometry": _filled_polygon_geometry(feature["geometry"]),
        }
        if bands:
            properties = feature.get("properties")
            if not isinstance(properties, dict):
                raise ValueError("El motor no identificó el tiempo de una zona.")
            contour = properties.get("contour")
            if isinstance(contour, bool) or not isinstance(contour, (int, float)):
                raise ValueError("El motor no identificó el tiempo de una zona.")
            band = next(
                (
                    index
                    for index, value in enumerate(contour_times, 1)
                    if math.isclose(contour, value, rel_tol=1e-6, abs_tol=1e-6)
                ),
                None,
            )
            if band is None:
                raise ValueError("El motor devolvió un tiempo de zona inesperado.")
            filled["properties"] = {**properties, "travelBand": band}
        filled_features.append(filled)
    if bands:
        filled_features.sort(
            key=lambda feature: feature["properties"]["travelBand"], reverse=True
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


def _decode_polyline6(encoded: str) -> list[list[float]]:
    coordinates: list[list[float]] = []
    index = latitude = longitude = 0
    while index < len(encoded):
        values = []
        for _ in range(2):
            result = shift = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            values.append(~(result >> 1) if result & 1 else result >> 1)
        latitude += values[0]
        longitude += values[1]
        coordinates.append([longitude / 1e6, latitude / 1e6])
    return coordinates


def road_route_shape(
    graph: Path,
    origin: tuple[float, float],
    destination: tuple[float, float],
    transport: str,
    cancelled: Callable[[], bool],
    *,
    cache: RoadActorCache | None = None,
) -> list[list[float]]:
    """Trazado [lon, lat] de la ruta vial entre dos puntos (lat, lon)."""
    actor = cache.actor(graph, transport) if cache else _road_actor(graph, transport)
    if cancelled():
        raise SearchCancelled
    response = actor.route(
        {
            "locations": [
                {"lat": origin[0], "lon": origin[1]},
                {"lat": destination[0], "lon": destination[1]},
            ],
            "costing": transport,
            "directions_type": "none",
        }
    )
    if cancelled():
        raise SearchCancelled
    legs = response.get("trip", {}).get("legs")
    if not isinstance(legs, list) or not legs or not isinstance(legs[0], dict):
        raise ValueError("El motor no devolvió el trazado de la ruta.")
    shape = legs[0].get("shape")
    if not isinstance(shape, str) or not shape:
        raise ValueError("El motor no devolvió el trazado de la ruta.")
    return _decode_polyline6(shape)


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
