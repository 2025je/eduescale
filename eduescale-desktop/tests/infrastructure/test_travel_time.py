import hashlib
import sys
from types import SimpleNamespace

import pytest

from eduescale.application.errors import SearchCancelled
from eduescale.domain.travel_time import straight_line_area
from eduescale.infrastructure.routing import roads


def test_straight_line_area_has_the_requested_geodesic_radius():
    area = straight_line_area((-12.0457, -77.0428), 3600, 40)
    assert area["geometry"]["type"] == "Polygon"
    ring = area["geometry"]["coordinates"][0]
    assert ring[0] == ring[-1]
    assert len(ring) == 129


def test_download_verifies_checksum_and_preserves_existing_graph(tmp_path, mocker):
    graph = tmp_path / "peru.tar"
    graph.write_bytes(b"existing")

    class Response:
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

        def iter_content(self, chunk_size):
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
    assert progress == [(len(body), len(body))]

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
    with pytest.raises(roads.requests.ConnectionError):
        roads.download_graph(graph, lambda: False, lambda *_: None)
    assert graph.read_bytes() == body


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
