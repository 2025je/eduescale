"""Compara límites distritales sin modificar los datos publicados."""

import math

from shapely import get_coordinates, make_valid
from shapely.errors import GEOSException
from shapely.geometry import shape


def _districts(data: dict, label: str) -> dict[str, tuple[dict, object]]:
    if data.get("type") != "FeatureCollection" or not isinstance(
        data.get("features"), list
    ):
        raise ValueError(f"{label}: se esperaba una colección de distritos.")
    districts = {}
    for feature in data["features"]:
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise ValueError(f"{label}: distrito inválido.")
        properties = feature.get("properties")
        if not isinstance(properties, dict):
            raise TypeError(f"{label}: propiedades de distrito inválidas.")
        code = properties.get("ubigeo")
        if (
            not isinstance(code, str)
            or len(code) != 6
            or not code.isascii()
            or not code.isdigit()
        ):
            raise ValueError(f"{label}: UBIGEO inválido: {code!r}.")
        if code in districts:
            raise ValueError(f"{label}: UBIGEO duplicado: {code}.")
        geometry_data = feature.get("geometry")
        if not isinstance(geometry_data, dict) or geometry_data.get("type") not in {
            "Polygon",
            "MultiPolygon",
        }:
            raise ValueError(f"{label}: geometría inválida para {code}.")
        try:
            geometry = shape(geometry_data)
        except (ValueError, TypeError, KeyError, GEOSException) as error:
            raise ValueError(f"{label}: geometría inválida para {code}.") from error
        if geometry.is_empty or not all(
            math.isfinite(value)
            for point in get_coordinates(geometry)
            for value in point
        ):
            raise ValueError(f"{label}: geometría vacía o no finita para {code}.")
        districts[code] = (properties, geometry)
    if not districts:
        raise ValueError(f"{label}: la colección no contiene distritos.")
    return districts


def compare_districts(baseline: dict, candidate: dict) -> dict:
    old = _districts(baseline, "Actual")
    new = _districts(candidate, "Candidato")
    old_codes, new_codes = set(old), set(new)

    def description(code: str, districts: dict) -> dict:
        return {"ubigeo": code, "distrito": districts[code][0].get("district")}

    changed = []
    repaired = []
    for code in sorted(old_codes | new_codes):
        for label, districts in (("actual", old), ("candidato", new)):
            if code in districts and not districts[code][1].is_valid:
                repaired.append({"ubigeo": code, "capa": label})
        if code not in old or code not in new:
            continue
        old_geometry, new_geometry = old[code][1], new[code][1]
        if not old_geometry.is_valid:
            old_geometry = make_valid(old_geometry)
        if not new_geometry.is_valid:
            new_geometry = make_valid(new_geometry)
        if not old_geometry.equals(new_geometry):
            changed.append(description(code, new))
    return {
        "added": [description(code, new) for code in sorted(new_codes - old_codes)],
        "removed": [description(code, old) for code in sorted(old_codes - new_codes)],
        "changed": changed,
        "repaired_invalid_geometries": repaired,
    }
