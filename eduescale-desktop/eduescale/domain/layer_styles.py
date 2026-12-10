import copy
import math
import re
from typing import Any

VISIT_STATUSES = frozenset({"visitado", "pendiente", "observaciones"})

DEFAULT_LAYER_STYLES: dict[str, dict[str, Any]] = {
    "schools": {
        "size": 1.0,
        "colorMode": "gestion",
        "color": "#176B50",
        "labels": False,
    },
    "districts": {
        "outlineColor": "#7E9188",
        "outlineWidth": 1.0,
    },
    "selectedDistricts": {
        "fillColor": "#176B50",
        "fillOpacity": 0.5,
        "outlineColor": "#104B39",
        "outlineWidth": 1.6,
    },
    "routes": {"color": "#1766D1", "width": 4.0, "showLabel": True, "path": "auto"},
    "reach": {
        "color": "#D14333",
        "opacity": 0.18,
        "band1": "#1A9850",
        "band2": "#B6DB6C",
        "band3": "#FDAE61",
        "band4": "#D7191C",
        "radiusKm": 5.0,
    },
    "roads": {
        "majorColor": "#B45309",
        "secondaryColor": "#D97706",
        "minorColor": "#8A9490",
        "majorWidth": 1.0,
        "secondaryWidth": 1.0,
        "minorWidth": 1.0,
    },
    "origin": {"color": "#D14333", "size": 8.0, "opacity": 1.0},
    "visits": {"visible": True},
}

_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_NUMBER_RANGES = {
    ("schools", "size"): (0.5, 3.0),
    ("districts", "outlineWidth"): (0.25, 4.0),
    ("selectedDistricts", "fillOpacity"): (0.0, 1.0),
    ("selectedDistricts", "outlineWidth"): (0.25, 6.0),
    ("routes", "width"): (1.0, 12.0),
    ("roads", "majorWidth"): (0.5, 4.0),
    ("roads", "secondaryWidth"): (0.5, 4.0),
    ("roads", "minorWidth"): (0.5, 4.0),
    ("reach", "opacity"): (0.0, 1.0),
    ("reach", "radiusKm"): (1.0, 100.0),
    ("origin", "size"): (3.0, 24.0),
    ("origin", "opacity"): (0.0, 1.0),
}


def _clean(group: str, key: str, value: Any, fallback: Any) -> Any:
    if isinstance(fallback, bool):
        return value if isinstance(value, bool) else fallback
    if (group, key) in _NUMBER_RANGES:
        low, high = _NUMBER_RANGES[(group, key)]
        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
        ):
            return min(high, max(low, float(value)))
        return fallback
    if key == "path":
        return value if value in {"auto", "road", "straight"} else fallback
    if key == "colorMode":
        return value if value in {"gestion", "nivel", "uniform"} else fallback
    if isinstance(value, str) and _COLOR.match(value):
        return value
    return fallback


def sanitize_layer_styles(raw: Any) -> dict[str, dict[str, Any]]:
    source = raw if isinstance(raw, dict) else {}
    result = copy.deepcopy(DEFAULT_LAYER_STYLES)
    for group, defaults in DEFAULT_LAYER_STYLES.items():
        values = source.get(group)
        if not isinstance(values, dict):
            continue
        for key, fallback in defaults.items():
            if key in values:
                result[group][key] = _clean(group, key, values[key], fallback)
    return result


def sanitize_visits(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    return {
        school_id: status
        for school_id, status in raw.items()
        if isinstance(school_id, str)
        and 0 < len(school_id) <= 64
        and status in VISIT_STATUSES
    }


def format_duration(seconds: float) -> str:
    minutes = math.ceil(seconds / 60)
    if minutes < 60:
        return f"{minutes} min"
    hours, remainder = divmod(minutes, 60)
    return f"{hours} h {remainder} min" if remainder else f"{hours} h"


def route_label(distance_km: float, seconds: float) -> str:
    return f"{distance_km:.1f} km · {format_duration(seconds)}"


def route_geojson(
    origin: tuple[float, float],
    destination: tuple[float, float],
    distance_km: float,
    seconds: float,
    shape: list[list[float]] | None = None,
) -> dict[str, Any] | None:
    points = (origin, destination)
    if not all(
        math.isfinite(lon) and math.isfinite(lat) and abs(lon) <= 180 and abs(lat) <= 90
        for lon, lat in points
    ):
        return None
    coordinates: list[Any] = [origin, destination]
    if shape and len(shape) >= 2:
        coordinates = [origin, *shape, destination]
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"label": route_label(distance_km, seconds)},
                "geometry": {
                    "type": "LineString",
                    "coordinates": coordinates,
                },
            }
        ],
    }
