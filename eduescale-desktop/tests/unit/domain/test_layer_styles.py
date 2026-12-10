from eduescale.domain.layer_styles import (
    DEFAULT_LAYER_STYLES,
    route_geojson,
    route_label,
    sanitize_layer_styles,
    sanitize_visits,
)


def test_sanitize_layer_styles_clamps_and_rejects_invalid_values():
    styles = sanitize_layer_styles(
        {
            "schools": {"size": 99, "colorMode": "x", "color": "red", "labels": True},
            "routes": {"width": float("nan"), "color": "#112233"},
            "unknown": {"a": 1},
        }
    )
    defaults = DEFAULT_LAYER_STYLES
    assert styles["schools"]["size"] == 3.0
    assert styles["schools"]["colorMode"] == "gestion"
    assert styles["schools"]["color"] == defaults["schools"]["color"]
    assert styles["schools"]["labels"] is True
    assert styles["routes"] == {**defaults["routes"], "color": "#112233"}
    assert "unknown" not in styles
    assert sanitize_layer_styles("bad") == defaults
    assert (
        sanitize_layer_styles({"routes": {"path": "road"}})["routes"]["path"] == "road"
    )
    assert sanitize_layer_styles({"routes": {"path": "x"}})["routes"]["path"] == "auto"
    origin = sanitize_layer_styles(
        {"origin": {"size": 99, "opacity": -1, "color": "#abcdef"}}
    )
    assert origin["origin"] == {"color": "#abcdef", "size": 24.0, "opacity": 0.0}
    reach = sanitize_layer_styles({"reach": {"radiusKm": 500, "band2": "#123456"}})
    assert reach["reach"]["radiusKm"] == 100.0
    assert reach["reach"]["band2"] == "#123456"
    assert reach["reach"]["band1"] == "#1A9850"
    roads = sanitize_layer_styles(
        {"roads": {"majorWidth": 99, "minorColor": "red", "width": 3}}
    )["roads"]
    assert roads["majorWidth"] == 4.0
    assert roads["minorColor"] == "#8A9490"
    assert "width" not in roads


def test_sanitize_visits_keeps_only_known_statuses():
    assert sanitize_visits({"1": "visitado", "2": "x", 3: "pendiente"}) == {
        "1": "visitado"
    }
    assert sanitize_visits([]) == {}


def test_route_label_formats_distance_and_duration():
    assert route_label(12.34, 45 * 60) == "12.3 km · 45 min"
    assert route_label(80, 3600 + 61) == "80.0 km · 1 h 2 min"
    assert route_label(5, 7200) == "5.0 km · 2 h"


def test_route_geojson_builds_line_and_rejects_invalid_coordinates():
    route = route_geojson((-77.0, -12.0), (-77.1, -12.1), 3.0, 600)
    feature = route["features"][0]
    assert feature["properties"]["label"] == "3.0 km · 10 min"
    assert feature["geometry"]["coordinates"] == [(-77.0, -12.0), (-77.1, -12.1)]
    assert route_geojson((-77.0, -12.0), (float("nan"), 0), 1, 60) is None
    assert route_geojson((200.0, 0.0), (0.0, 0.0), 1, 60) is None

    shaped = route_geojson(
        (-77.0, -12.0), (-77.1, -12.1), 3.0, 600, [[-77.05, -12.0], [-77.05, -12.1]]
    )
    assert shaped["features"][0]["geometry"]["coordinates"] == [
        (-77.0, -12.0),
        [-77.05, -12.0],
        [-77.05, -12.1],
        (-77.1, -12.1),
    ]
