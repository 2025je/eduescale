import hashlib
import math
import sys
import threading
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eduescale.application.errors import SearchCancelled
from eduescale.domain.travel_time import (
    road_extent_circle,
    straight_line_area,
    straight_line_seconds,
)
from eduescale.infrastructure.routing import roads


def test_straight_line_area_has_the_requested_geodesic_radius():
    area = straight_line_area((-12.0457, -77.0428), 3600, 40)
    assert area["geometry"]["type"] == "Polygon"
    ring = area["geometry"]["coordinates"][0]
    assert ring[0] == ring[-1]
    assert len(ring) == 129


def test_road_extent_circle_uses_the_farthest_vertex_of_every_polygon():
    origin = (-12.0, -77.0)
    farthest = [-76.7, -11.8]
    area = {
        "type": "FeatureCollection",
        "features": [
            {
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[-77, -12], [-76.99, -12], [-77, -11.99], [-77, -12]]
                    ],
                }
            },
            {
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": [
                        [[[-77, -12], [-76.9, -12], [-77, -11.9], [-77, -12]]],
                        [[[-77, -12], farthest, [-77, -11.9], [-77, -12]]],
                    ],
                }
            },
        ],
    }
    circle = road_extent_circle(origin, area)
    ring = circle["geometry"]["coordinates"][0]
    expected_seconds = straight_line_seconds(origin, (farthest[1], farthest[0]), 1)
    assert ring[0] == pytest.approx(farthest, abs=1e-9)
    assert ring[-1] == ring[0]
    assert len(ring) == 129
    for longitude, latitude in ring:
        assert straight_line_seconds(origin, (latitude, longitude), 1) == pytest.approx(
            expected_seconds, rel=1e-9
        )


@pytest.mark.parametrize(
    "area",
    [
        {"type": "FeatureCollection", "features": []},
        {
            "type": "FeatureCollection",
            "features": [{"geometry": {"type": "Point", "coordinates": [0, 0]}}],
        },
        {
            "type": "FeatureCollection",
            "features": [
                {"geometry": {"type": "Polygon", "coordinates": [[[float("nan"), 0]]]}}
            ],
        },
    ],
)
def test_road_extent_circle_rejects_invalid_polygons(area):
    with pytest.raises(ValueError, match="área por carretera"):
        road_extent_circle((0, 0), area)


def test_download_verifies_checksum_and_preserves_existing_graph(tmp_path, mocker):
    graph = tmp_path / "peru.tar"
    graph.write_bytes(b"existing")

    class Response:
        status_code = 200

        def __init__(self, content, text=""):
            self.content = content
            self.text = text
            self.headers = {"Content-Length": str(len(content))}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def raise_for_status(self):
            pass

        def iter_content(self, *_args, **_kwargs):
            yield self.content

    body = b"new graph"
    checksum = hashlib.sha256(body).hexdigest()
    get = mocker.patch.object(
        roads.requests,
        "get",
        side_effect=[Response(b"", checksum), Response(body)],
    )
    progress = []
    roads.download_graph(graph, lambda: False, lambda *args: progress.append(args))
    assert graph.read_bytes() == body
    assert progress == [(0, len(body)), (len(body), len(body))]

    get.side_effect = [Response(b"", checksum), Response(b"wrong")]
    with pytest.raises(ValueError, match="incompleta o dañada"):
        roads.download_graph(graph, lambda: False, lambda *_: None)
    assert graph.read_bytes() == body
    assert list(tmp_path.glob("*.part")) == []

    get.side_effect = [Response(b"", checksum), Response(body)]
    with pytest.raises(SearchCancelled):
        roads.download_graph(graph, lambda: True, lambda *_: None)
    assert graph.read_bytes() == body

    get.side_effect = roads.requests.ConnectionError("sin conexión")
    mocker.patch.object(roads.time, "sleep")
    with pytest.raises(roads.requests.ConnectionError):
        roads.download_graph(graph, lambda: False, lambda *_: None)
    assert graph.read_bytes() == body


class RoadDownloadResponse:
    def __init__(self, *, status=200, headers=None, text="", chunks=()):
        self.status_code = status
        self.headers = headers or {}
        self.text = text
        self.chunks = chunks

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        pass

    def raise_for_status(self):
        if self.status_code >= 400:
            raise roads.requests.HTTPError(f"HTTP {self.status_code}", response=self)

    def iter_content(self, **_kwargs):
        for chunk in self.chunks:
            if isinstance(chunk, Exception):
                raise chunk
            yield chunk


def test_download_retries_checksum_and_resumes_interrupted_stream(tmp_path, mocker):
    graph = tmp_path / "peru.tar"
    graph.write_bytes(b"old")
    body = b"abcdef"
    checksum = hashlib.sha256(body).hexdigest()
    get = mocker.patch.object(
        roads.requests,
        "get",
        side_effect=[
            RoadDownloadResponse(status=429, headers={"Retry-After": "1"}),
            RoadDownloadResponse(text=checksum),
            RoadDownloadResponse(
                headers={"Content-Length": "6", "ETag": '"version"'},
                chunks=[b"abc", roads.requests.ConnectionError("connection lost")],
            ),
            RoadDownloadResponse(
                status=206,
                headers={"Content-Range": "bytes 3-5/6", "Content-Length": "3"},
                chunks=[b"def"],
            ),
        ],
    )
    mocker.patch.object(roads.time, "sleep")
    progress = []
    messages = []
    roads.download_graph(
        graph, lambda: False, lambda *args: progress.append(args), messages.append
    )

    assert graph.read_bytes() == body
    assert progress[-1] == (6, 6)
    assert any("Reintentando" in message for message in messages)
    assert get.call_args_list[-1].kwargs["headers"]["Range"] == "bytes=3-"
    assert get.call_args_list[-1].kwargs["headers"]["If-Range"] == '"version"'
    assert not list(tmp_path.glob("*.part"))


def test_download_restarts_when_server_ignores_range(tmp_path, mocker):
    body = b"abcdef"
    checksum = hashlib.sha256(body).hexdigest()
    mocker.patch.object(
        roads.requests,
        "get",
        side_effect=[
            RoadDownloadResponse(text=checksum),
            RoadDownloadResponse(
                headers={"Content-Length": "6"},
                chunks=[b"abc", roads.requests.ConnectionError("lost")],
            ),
            RoadDownloadResponse(headers={"Content-Length": "6"}, chunks=[body]),
        ],
    )
    mocker.patch.object(roads.time, "sleep")
    progress = []
    graph = tmp_path / "peru.tar"
    roads.download_graph(graph, lambda: False, lambda *args: progress.append(args))
    assert graph.read_bytes() == body
    assert (0, 6) in progress


def test_download_rejects_bad_resume_response_and_preserves_graph(tmp_path, mocker):
    graph = tmp_path / "peru.tar"
    graph.write_bytes(b"old")
    mocker.patch.object(
        roads.requests,
        "get",
        side_effect=[
            RoadDownloadResponse(text=hashlib.sha256(b"abcdef").hexdigest()),
            RoadDownloadResponse(
                headers={"Content-Length": "6"},
                chunks=[b"abc", roads.requests.ConnectionError("lost")],
            ),
            RoadDownloadResponse(
                status=206, headers={"Content-Range": "bytes 2-5/6"}, chunks=[b"cdef"]
            ),
        ],
    )
    mocker.patch.object(roads.time, "sleep")
    with pytest.raises(ValueError, match="rango"):
        roads.download_graph(graph, lambda: False, lambda *_: None)
    assert graph.read_bytes() == b"old"
    assert not list(tmp_path.glob("*.part"))


def test_download_checks_free_space_before_reading(tmp_path, mocker):
    graph = tmp_path / "peru.tar"
    graph.write_bytes(b"old")
    mocker.patch.object(
        roads.requests,
        "get",
        side_effect=[
            RoadDownloadResponse(text=hashlib.sha256(b"abcdef").hexdigest()),
            RoadDownloadResponse(headers={"Content-Length": "6"}, chunks=[b"abcdef"]),
        ],
    )
    mocker.patch.object(
        roads.shutil, "disk_usage", return_value=SimpleNamespace(free=5)
    )
    with pytest.raises(OSError, match="Espacio"):
        roads.download_graph(graph, lambda: False, lambda *_: None)
    assert graph.read_bytes() == b"old"
    assert not list(tmp_path.glob("*.part"))


@pytest.mark.parametrize("status", [429, 500, 503, 599])
def test_download_retries_transient_http_errors(tmp_path, mocker, status):
    body = b"graph"
    get = mocker.patch.object(
        roads.requests,
        "get",
        side_effect=[
            RoadDownloadResponse(text=hashlib.sha256(body).hexdigest()),
            RoadDownloadResponse(status=status),
            RoadDownloadResponse(headers={"Content-Length": "5"}, chunks=[body]),
        ],
    )
    mocker.patch.object(roads.time, "sleep")
    roads.download_graph(tmp_path / "peru.tar", lambda: False, lambda *_: None)
    assert get.call_count == 3


def test_download_does_not_retry_permanent_http_error(tmp_path, mocker):
    get = mocker.patch.object(
        roads.requests, "get", return_value=RoadDownloadResponse(status=404)
    )
    with pytest.raises(roads.requests.HTTPError):
        roads.download_graph(tmp_path / "peru.tar", lambda: False, lambda *_: None)
    assert get.call_count == 1


def test_download_retries_short_response_and_reports_exhaustion(tmp_path, mocker):
    graph = tmp_path / "peru.tar"
    graph.write_bytes(b"old")
    get = mocker.patch.object(
        roads.requests,
        "get",
        side_effect=[
            RoadDownloadResponse(text=hashlib.sha256(b"abcdef").hexdigest()),
            RoadDownloadResponse(headers={"Content-Length": "6"}, chunks=[b"abc"]),
            *[roads.requests.ConnectionError("offline")] * roads.DOWNLOAD_RETRIES,
        ],
    )
    mocker.patch.object(roads.time, "sleep")
    with pytest.raises(roads.requests.ConnectionError, match="offline"):
        roads.download_graph(graph, lambda: False, lambda *_: None)
    assert get.call_count == roads.DOWNLOAD_RETRIES + 2
    assert graph.read_bytes() == b"old"
    assert not list(tmp_path.glob("*.part"))


def test_download_can_cancel_during_retry_backoff(tmp_path, mocker):
    graph = tmp_path / "peru.tar"
    graph.write_bytes(b"old")
    get = mocker.patch.object(
        roads.requests, "get", side_effect=roads.requests.ConnectionError("offline")
    )
    cancelled = threading.Event()
    mocker.patch.object(roads.time, "sleep", side_effect=lambda _: cancelled.set())
    with pytest.raises(SearchCancelled):
        roads.download_graph(graph, cancelled.is_set, lambda *_: None)
    assert get.call_count == 1
    assert graph.read_bytes() == b"old"


def test_download_backoff_increases_and_limits_retry_after(mocker):
    sleep = mocker.patch.object(roads.time, "sleep")
    for attempt, expected in enumerate((0.5, 1.0, 2.0)):
        sleep.reset_mock()
        roads._wait_for_download_retry(
            roads.requests.ConnectionError("offline"), attempt, lambda: False, None
        )
        assert sum(call.args[0] for call in sleep.call_args_list) == pytest.approx(
            expected
        )

    sleep.reset_mock()
    response = RoadDownloadResponse(status=429, headers={"Retry-After": "120"})
    error = roads.requests.HTTPError("HTTP 429", response=response)
    roads._wait_for_download_retry(error, 0, lambda: False, None)
    assert sum(call.args[0] for call in sleep.call_args_list) == pytest.approx(30)


def test_download_checks_space_with_unknown_content_length(tmp_path, mocker):
    body = b"graph"
    mocker.patch.object(
        roads.requests,
        "get",
        side_effect=[
            RoadDownloadResponse(text=hashlib.sha256(body).hexdigest()),
            RoadDownloadResponse(chunks=[body]),
        ],
    )
    mocker.patch.object(
        roads.shutil, "disk_usage", return_value=SimpleNamespace(free=4)
    )
    with pytest.raises(OSError, match="Espacio"):
        roads.download_graph(tmp_path / "peru.tar", lambda: False, lambda *_: None)
    assert not list(tmp_path.glob("*.part"))


def test_download_accepts_verified_complete_data_after_connection_error(
    tmp_path, mocker
):
    body = b"graph"
    mocker.patch.object(
        roads.requests,
        "get",
        side_effect=[
            RoadDownloadResponse(text=hashlib.sha256(body).hexdigest()),
            RoadDownloadResponse(
                headers={"Content-Length": "5"},
                chunks=[body, roads.requests.ConnectionError("lost")],
            ),
        ],
    )
    graph = tmp_path / "peru.tar"
    roads.download_graph(graph, lambda: False, lambda *_: None)
    assert graph.read_bytes() == body


def test_download_resumes_real_interrupted_http_stream(tmp_path, mocker):
    body = b"a" * (64 * 1024) + b"remaining bytes"
    checksum = hashlib.sha256(body).hexdigest()
    ranges = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.endswith(".sha256"):
                data = checksum.encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            requested_range = self.headers.get("Range")
            ranges.append(requested_range)
            if requested_range is None:
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("ETag", '"road-graph"')
                self.end_headers()
                self.wfile.write(body[: 64 * 1024])
                self.wfile.flush()
                self.close_connection = True
            else:
                start = 64 * 1024
                self.send_response(206)
                self.send_header(
                    "Content-Range", f"bytes {start}-{len(body) - 1}/{len(body)}"
                )
                self.send_header("Content-Length", str(len(body) - start))
                self.end_headers()
                self.wfile.write(body[start:])

        def log_message(self, _format, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        mocker.patch.object(
            roads, "ROAD_RELEASE", f"http://127.0.0.1:{server.server_port}"
        )
        mocker.patch.object(roads.time, "sleep")
        graph = tmp_path / "peru.tar"
        roads.download_graph(graph, lambda: False, lambda *_: None)
        assert graph.read_bytes() == body
        assert ranges == [None, "bytes=65536-"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_download_cancellation_during_stream_cleans_partial(tmp_path, mocker):
    graph = tmp_path / "peru.tar"
    graph.write_bytes(b"old")
    cancelled = threading.Event()
    mocker.patch.object(
        roads.requests,
        "get",
        side_effect=[
            RoadDownloadResponse(text=hashlib.sha256(b"abcdef").hexdigest()),
            RoadDownloadResponse(
                headers={"Content-Length": "6"}, chunks=[b"abc", b"def"]
            ),
        ],
    )
    with pytest.raises(SearchCancelled):
        roads.download_graph(graph, cancelled.is_set, lambda *_: cancelled.set())
    assert graph.read_bytes() == b"old"
    assert not list(tmp_path.glob("*.part"))


def test_road_area_passes_transport_and_rejects_bad_response(tmp_path, mocker):
    actor = mocker.Mock()
    exterior = [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]
    hole = [[1, 1], [2, 1], [2, 2], [1, 2], [1, 1]]
    actor.isochrone.return_value = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [exterior, hole],
                },
                "properties": {},
            }
        ],
    }
    mocker.patch.object(roads, "_road_actor", return_value=actor)
    result = roads.road_area(tmp_path, (-12, -77), 60, "pedestrian", lambda: False)
    result_geometry = result["features"][0]["geometry"]
    assert result_geometry == {"type": "Polygon", "coordinates": [exterior]}
    request = actor.isochrone.call_args.args[0]
    assert request["costing"] == "pedestrian"
    assert request["contours"] == [{"time": 60}]
    assert request["polygons"] is True

    actor.isochrone.return_value = {
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": [[exterior, hole], [exterior, hole]],
                },
                "properties": {},
            }
        ]
    }
    multipolygon = roads.road_area(tmp_path, (-12, -77), 60, "auto", lambda: False)
    assert multipolygon["features"][0]["geometry"] == {
        "type": "MultiPolygon",
        "coordinates": [[exterior], [exterior]],
    }

    actor.isochrone.return_value = {"features": []}
    with pytest.raises(ValueError, match="área de alcance"):
        roads.road_area(tmp_path, (-12, -77), 60, "auto", lambda: False)
    with pytest.raises(ValueError, match="120 minutos"):
        roads.road_area(tmp_path, (-12, -77), 121, "auto", lambda: False)
    with pytest.raises(SearchCancelled):
        roads.road_area(tmp_path, (-12, -77), 60, "auto", lambda: True)


@pytest.mark.parametrize("minutes", [1, 61, 120])
def test_road_area_requests_four_relative_bands(tmp_path, mocker, minutes):
    contour_times = [minutes * index / 4 for index in range(1, 5)]
    geometry = {
        "type": "Polygon",
        "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]],
    }
    actor = mocker.Mock()
    actor.isochrone.return_value = {
        "features": [
            {"geometry": geometry, "properties": {"contour": value}}
            for value in contour_times
        ]
    }
    mocker.patch.object(roads, "_road_actor", return_value=actor)

    result = roads.road_area(
        tmp_path, (0, 0), minutes, "auto", lambda: False, bands=True
    )

    assert actor.isochrone.call_args.args[0]["contours"] == [
        {"time": value} for value in contour_times
    ]
    assert [feature["properties"]["travelBand"] for feature in result["features"]] == [
        4,
        3,
        2,
        1,
    ]


def test_road_bands_reject_unidentified_contours(tmp_path, mocker):
    actor = mocker.Mock()
    actor.isochrone.return_value = {
        "features": [
            {
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]],
                },
                "properties": {"contour": 10},
            }
        ]
    }
    mocker.patch.object(roads, "_road_actor", return_value=actor)
    with pytest.raises(ValueError, match="tiempo de zona inesperado"):
        roads.road_area(tmp_path, (0, 0), 60, "auto", lambda: False, bands=True)


def test_road_area_measures_preparation_and_native_calculation(tmp_path, mocker):
    actor = mocker.Mock()
    actor.isochrone.return_value = {
        "features": [
            {
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
                }
            }
        ]
    }
    mocker.patch.object(roads, "_road_actor", return_value=actor)
    mocker.patch.object(roads, "perf_counter", side_effect=[10.0, 11.25, 14.75])
    measurements = []
    roads.road_area(
        tmp_path,
        (0, 0),
        60,
        "auto",
        lambda: False,
        timings=lambda preparation, calculation: measurements.append(
            (preparation, calculation)
        ),
    )
    assert measurements == [(1.25, 3.5)]


def test_road_metrics_returns_one_school_distance_and_time(tmp_path, mocker):
    class ValhallaError(Exception):
        code = 171

    actor = mocker.Mock()
    actor.matrix.return_value = {
        "sources_to_targets": [
            [{"from_index": 0, "to_index": 0, "distance": 8.4, "time": 720}]
        ]
    }
    mocker.patch.dict(
        sys.modules, {"valhalla": SimpleNamespace(ValhallaError=ValhallaError)}
    )
    cache = mocker.Mock()
    cache.actor.return_value = actor

    assert roads.road_metrics(
        tmp_path, (-12, -77), (-12.1, -77.2), "auto", lambda: False, cache=cache
    ) == (8.4, 720)
    request = actor.matrix.call_args.args[0]
    assert request["targets"] == [{"lat": -12.1, "lon": -77.2}]
    assert request["units"] == "kilometers"


def _encode_polyline6(points):
    encoded, previous = "", (0, 0)
    for lon, lat in points:
        current = (round(lat * 1e6), round(lon * 1e6))
        for value, last in zip(current, previous, strict=True):
            delta = value - last
            delta = ~(delta << 1) if delta < 0 else delta << 1
            while delta >= 0x20:
                encoded += chr((0x20 | (delta & 0x1F)) + 63)
                delta >>= 5
            encoded += chr(delta + 63)
        previous = current
    return encoded


def test_road_route_shape_decodes_the_engine_polyline(tmp_path, mocker):
    points = [[-77.0, -12.0], [-77.0123, -12.0456], [-77.2, -12.1]]
    actor = mocker.Mock()
    actor.route.return_value = {
        "trip": {"legs": [{"shape": _encode_polyline6(points)}]}
    }
    cache = mocker.Mock()
    cache.actor.return_value = actor

    shape = roads.road_route_shape(
        tmp_path, (-12, -77), (-12.1, -77.2), "auto", lambda: False, cache=cache
    )

    assert shape == points
    request = actor.route.call_args.args[0]
    assert request["locations"][1] == {"lat": -12.1, "lon": -77.2}


def test_road_metrics_many_returns_metrics_and_marks_unreachable_destinations(
    tmp_path, mocker
):
    class ValhallaError(Exception):
        code = 171

    actor = mocker.Mock()
    actor.matrix.return_value = {
        "sources_to_targets": [
            [
                {"from_index": 0, "to_index": 0, "distance": 8.4, "time": 720},
                {"from_index": 0, "to_index": 1, "error_code": 171},
            ]
        ]
    }
    mocker.patch.dict(
        sys.modules, {"valhalla": SimpleNamespace(ValhallaError=ValhallaError)}
    )
    cache = mocker.Mock()
    cache.actor.return_value = actor

    results = roads.road_metrics_many(
        tmp_path,
        (-12, -77),
        [(-12.1, -77.2), (-12.2, -77.3)],
        "auto",
        lambda: False,
        cache=cache,
    )

    assert results == [(8.4, 720.0), None]
    request = actor.matrix.call_args.args[0]
    assert request["targets"] == [
        {"lat": -12.1, "lon": -77.2},
        {"lat": -12.2, "lon": -77.3},
    ]
    assert request["units"] == "kilometers"


def test_road_metrics_rejects_incomplete_route_data(tmp_path, mocker):
    class ValhallaError(Exception):
        code = 171

    actor = mocker.Mock()
    actor.matrix.return_value = {
        "sources_to_targets": [[{"from_index": 0, "to_index": 0, "distance": 8.4}]]
    }
    mocker.patch.dict(
        sys.modules, {"valhalla": SimpleNamespace(ValhallaError=ValhallaError)}
    )
    cache = mocker.Mock()
    cache.actor.return_value = actor

    with pytest.raises(ValueError, match="tiempo no válida"):
        roads.road_metrics(tmp_path, (0, 0), (1, 1), "auto", lambda: False, cache=cache)


def test_actor_cache_reuses_and_invalidates_changed_graph(tmp_path, mocker):
    graph = tmp_path / "peru.tar"
    graph.write_bytes(b"first")
    create = mocker.patch.object(roads, "_road_actor", side_effect=lambda *_: object())
    cache = roads.RoadActorCache()
    actor = cache.actor(graph, "auto")
    assert cache.actor(graph, "auto") is actor
    assert cache.actor(graph, "pedestrian") is not actor
    graph.write_bytes(b"replacement graph")
    cache.actor(graph, "pedestrian")
    assert create.call_count == 3


@pytest.mark.parametrize(
    ("checksum", "message"),
    [("", "vacío"), ("not-a-sha256", "no es válido")],
)
def test_download_rejects_bad_checksum_without_touching_existing_graph(
    tmp_path, mocker, checksum, message
):
    graph = tmp_path / "peru.tar"
    graph.write_bytes(b"existing")
    response = mocker.MagicMock()
    response.__enter__.return_value = response
    response.text = checksum
    get = mocker.patch.object(roads.requests, "get", return_value=response)

    with pytest.raises(ValueError, match=message):
        roads.download_graph(graph, lambda: False, lambda *_: None)
    assert get.call_count == 1
    assert graph.read_bytes() == b"existing"
    assert not list(tmp_path.glob("*.part"))


@pytest.mark.parametrize(
    "geometry",
    [
        {"type": "Point", "coordinates": [0, 0]},
        {"type": "Polygon", "coordinates": []},
        {"type": "Polygon", "coordinates": [[[0, 0]]]},
        {"type": "MultiPolygon", "coordinates": []},
        {"type": "MultiPolygon", "coordinates": [[[[0, 0]]]]},
    ],
)
def test_road_area_rejects_invalid_geometry(tmp_path, mocker, geometry):
    actor = mocker.Mock()
    actor.isochrone.return_value = {"features": [{"geometry": geometry}]}
    mocker.patch.object(roads, "_road_actor", return_value=actor)
    with pytest.raises(ValueError, match="área de alcance"):
        roads.road_area(tmp_path, (0, 0), 30, "auto", lambda: False)


def test_road_area_cancels_after_native_calculation(tmp_path, mocker):
    actor = mocker.Mock()
    mocker.patch.object(roads, "_road_actor", return_value=actor)
    cancelled = mocker.Mock(side_effect=[False, True])
    with pytest.raises(SearchCancelled):
        roads.road_area(tmp_path, (0, 0), 30, "auto", cancelled)
    actor.isochrone.assert_called_once()


@pytest.mark.parametrize("code", [154, 170, 171, 999])
def test_road_metrics_translates_only_unreachable_route_errors(tmp_path, mocker, code):
    class ValhallaError(Exception):
        def __init__(self, code):
            super().__init__("native error")
            self.code = code

    mocker.patch.dict(
        sys.modules, {"valhalla": SimpleNamespace(ValhallaError=ValhallaError)}
    )
    cache = mocker.Mock()
    cache.actor.return_value.matrix.side_effect = ValhallaError(code)
    expected_error = ValueError if code in {154, 170, 171} else ValhallaError
    with pytest.raises(expected_error) as error:
        roads.road_metrics(tmp_path, (0, 0), (1, 1), "auto", lambda: False, cache=cache)
    if expected_error is ValueError:
        assert "No se encontró una ruta vial" in str(error.value)


@pytest.mark.parametrize(
    ("response", "message"),
    [
        ({}, "incompleta"),
        ({"sources_to_targets": [[]]}, "incompleta"),
        (
            {"sources_to_targets": [[{"from_index": 1, "to_index": 0}]]},
            "matriz de rutas no válida",
        ),
        (
            {
                "sources_to_targets": [
                    [{"from_index": 0, "to_index": 0, "distance": -1, "time": 10}]
                ]
            },
            "distancia no válida",
        ),
        (
            {
                "sources_to_targets": [
                    [{"from_index": 0, "to_index": 0, "distance": 1, "time": True}]
                ]
            },
            "tiempo no válida",
        ),
    ],
)
def test_road_metrics_rejects_invalid_matrix_values(
    tmp_path, mocker, response, message
):
    class ValhallaError(Exception):
        pass

    mocker.patch.dict(
        sys.modules, {"valhalla": SimpleNamespace(ValhallaError=ValhallaError)}
    )
    cache = mocker.Mock()
    cache.actor.return_value.matrix.return_value = response
    with pytest.raises(ValueError, match=message):
        roads.road_metrics(tmp_path, (0, 0), (1, 1), "auto", lambda: False, cache=cache)


def test_road_actor_validates_input_and_configures_graph(tmp_path, mocker):
    graph = tmp_path / "peru.tar"
    mocker.patch.object(roads, "sys", SimpleNamespace(version_info=(3, 14)))
    with pytest.raises(ValueError, match="medio de transporte"):
        roads._road_actor(graph, "bike")
    with pytest.raises(FileNotFoundError, match="Descarga primero"):
        roads._road_actor(graph, "auto")

    graph.touch()
    configuration = {
        "mjolnir": {},
        "loki": {"service_defaults": {}},
        "service_limits": {"auto": {}},
    }
    actor = mocker.Mock()
    get_config = mocker.Mock(return_value=configuration)
    mocker.patch.dict(
        sys.modules, {"valhalla": SimpleNamespace(Actor=actor, get_config=get_config)}
    )
    mocker.patch.object(roads, "_native_path", return_value="native-path")
    roads._road_actor(graph, "auto")

    get_config.assert_called_once_with(tile_extract=graph, tile_dir="")
    actor.assert_called_once_with(configuration)
    assert configuration["mjolnir"]["tile_extract"] == "native-path"
    assert configuration["mjolnir"]["traffic_extract"] == ""
    assert configuration["loki"]["service_defaults"]["search_cutoff"] == 35_000
    assert configuration["service_limits"]["auto"]["max_matrix_distance"] == 5_000_000


@pytest.mark.skipif(sys.version_info < (3, 12), reason="Valhalla requires Python 3.12")
def test_installed_valhalla_exposes_routing_api(tmp_path):
    from valhalla import Actor, ValhallaError, get_config

    graph = tmp_path / "peru.tar"
    graph.touch()
    configuration = get_config(tile_extract=graph, tile_dir="")

    assert Path(configuration["mjolnir"]["tile_extract"]) == graph
    assert callable(Actor)
    assert issubclass(ValhallaError, Exception)


@pytest.mark.skipif(sys.version_info >= (3, 12), reason="Python supports Valhalla")
def test_road_actor_rejects_unsupported_python(tmp_path):
    with pytest.raises(RuntimeError, match="Python 3.12 o superior"):
        roads._road_actor(tmp_path / "peru.tar", "auto")


peru_coordinates = st.tuples(
    st.floats(min_value=-18, max_value=0, allow_nan=False, allow_infinity=False),
    st.floats(min_value=-81, max_value=-68, allow_nan=False, allow_infinity=False),
)


def _great_circle_km(origin, destination):
    def unit_vector(point):
        latitude, longitude = map(math.radians, point)
        return (
            math.cos(latitude) * math.cos(longitude),
            math.cos(latitude) * math.sin(longitude),
            math.sin(latitude),
        )

    a, b = unit_vector(origin), unit_vector(destination)
    cross = (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )
    return 6371.0088 * math.atan2(math.hypot(*cross), sum(x * y for x, y in zip(a, b)))


@given(
    origin=peru_coordinates,
    destination=peru_coordinates,
    speed=st.floats(min_value=1, max_value=120, allow_nan=False, allow_infinity=False),
)
def test_straight_line_time_is_symmetric_and_scales_with_speed(
    origin, destination, speed
):
    seconds = straight_line_seconds(origin, destination, speed)
    assert seconds == pytest.approx(
        _great_circle_km(origin, destination) / speed * 3600, abs=1e-7
    )
    assert seconds == pytest.approx(
        straight_line_seconds(destination, origin, speed), abs=1e-8
    )
    assert seconds == pytest.approx(
        2 * straight_line_seconds(origin, destination, speed * 2), abs=1e-8
    )


@given(
    origin=peru_coordinates,
    minutes=st.integers(min_value=5, max_value=120),
    speed=st.integers(min_value=5, max_value=120),
)
def test_straight_line_area_has_the_requested_radius_for_all_bearings(
    origin, minutes, speed
):
    ring = straight_line_area(origin, minutes * 60, speed)["geometry"]["coordinates"][0]
    assert len(ring) == 129
    assert ring[0] == ring[-1]
    for longitude, latitude in ring[:-1]:
        assert _great_circle_km(origin, (latitude, longitude)) == pytest.approx(
            speed * minutes / 60, abs=1e-7
        )


@given(
    longitude=st.integers(min_value=-8000, max_value=-6900),
    latitude=st.integers(min_value=-1700, max_value=-100),
    width=st.integers(min_value=4, max_value=100),
    height=st.integers(min_value=4, max_value=100),
    multipolygon=st.booleans(),
)
def test_road_area_removes_holes_without_changing_exteriors(
    longitude, latitude, width, height, multipolygon
):
    x, y = longitude / 100, latitude / 100
    w, h = width / 100, height / 100
    exterior = [[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]]
    hole = [
        [x + w / 4, y + h / 4],
        [x + w / 2, y + h / 4],
        [x + w / 2, y + h / 2],
        [x + w / 4, y + h / 2],
        [x + w / 4, y + h / 4],
    ]
    polygon = [exterior, hole]
    geometry = {
        "type": "MultiPolygon" if multipolygon else "Polygon",
        "coordinates": [polygon, polygon] if multipolygon else polygon,
    }
    original = {"features": [{"geometry": geometry, "properties": {"name": "area"}}]}
    original_copy = deepcopy(original)
    actor = SimpleNamespace(isochrone=lambda _request: original)
    cache = SimpleNamespace(actor=lambda _path, _transport: actor)

    result = roads.road_area(
        Path("unused"), (-12, -77), 30, "auto", lambda: False, cache=cache
    )

    expected_coordinates = [[exterior], [exterior]] if multipolygon else [exterior]
    assert result["features"][0]["geometry"]["coordinates"] == expected_coordinates
    assert result["features"][0]["properties"] == {"name": "area"}
    assert original == original_copy


@given(
    west=st.integers(min_value=1, max_value=200),
    east=st.integers(min_value=1, max_value=200),
    north=st.integers(min_value=1, max_value=200),
    south=st.integers(min_value=1, max_value=200),
)
def test_road_extent_circle_reaches_the_farthest_generated_vertex(
    west, east, north, south
):
    origin = (-12.0, -77.0)
    vertices = [
        [-77 - west / 100, -12 - south / 100],
        [-77 + east / 100, -12 - south / 100],
        [-77 + east / 100, -12 + north / 100],
        [-77 - west / 100, -12 + north / 100],
    ]
    area = {
        "type": "FeatureCollection",
        "features": [
            {
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [vertices + [vertices[0]]],
                }
            }
        ],
    }
    radius = max(_great_circle_km(origin, (lat, lon)) for lon, lat in vertices)
    ring = road_extent_circle(origin, area)["geometry"]["coordinates"][0]
    assert ring[0] == ring[-1]
    for longitude, latitude in ring[:-1]:
        assert _great_circle_km(origin, (latitude, longitude)) == pytest.approx(
            radius, abs=1e-7
        )
