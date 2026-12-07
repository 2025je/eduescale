"""Genera los límites de Perú como PMTiles vectorial y un índice liviano.

Uso (las dependencias solo se necesitan para generar los archivos):

    uv run --project eduescale-desktop --with shapely --with mapbox-vector-tile ^
        --with pmtiles python eduescale-desktop/scripts/geo/build_boundary_tiles.py

Entradas: ``districts_map.json`` y ``districts_map_hierarchy.json``.
Salidas en ``eduescale/gui/assets``:

* ``limites.pmtiles``: capa ``boundaries`` (polígonos de departamentos,
  provincias y distritos) y capa ``labels`` (un punto por límite).
* ``boundaries_index.json``: propiedades, geometría simplificada y cajas de
  cada límite para ajustar la cámara y resolver consultas geográficas.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
from collections import defaultdict
from pathlib import Path

import mapbox_vector_tile
import numpy as np
import shapely
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import write
from shapely.geometry import box, mapping, shape

ASSETS = Path(__file__).resolve().parents[2] / "eduescale" / "gui" / "assets"
EARTH_RADIUS = 6378137.0
ORIGIN = math.pi * EARTH_RADIUS
EXTENT = 4096
MIN_ZOOM = 0
MAX_ZOOM = 10
INDEX_TOLERANCE = 0.004
INDEX_DECIMALS = 3
TILE_BUFFER = 64 / EXTENT
# Huecos menores (m²) son rendijas del disuelto de límites y se dibujan como puntos.
SLIVER_AREA = 2e5
POLYGONAL = {"Polygon", "MultiPolygon"}


def project(geometry):
    def to_mercator(coordinates: np.ndarray) -> np.ndarray:
        longitude = np.radians(coordinates[:, 0])
        latitude = np.radians(np.clip(coordinates[:, 1], -85.0511, 85.0511))
        x = EARTH_RADIUS * longitude
        y = EARTH_RADIUS * np.log(np.tan(math.pi / 4 + latitude / 2))
        return np.column_stack([x, y])

    return shapely.transform(geometry, to_mercator)


def load_levels() -> dict[str, list[dict]]:
    districts = json.loads((ASSETS / "districts_map.json").read_text(encoding="utf-8"))
    hierarchy = json.loads(
        (ASSETS / "districts_map_hierarchy.json").read_text(encoding="utf-8")
    )
    levels = {
        "department": hierarchy["departments"]["features"],
        "province": hierarchy["provinces"]["features"],
        "district": districts["features"],
    }
    assert [len(levels[name]) for name in levels] == [25, 196, 1892], (
        "Datos incompletos"
    )
    return levels


def tile_properties(level: str, properties: dict) -> dict:
    if level == "district":
        code, label = properties["ubigeo"], properties["district"]
        names = {
            "district": properties["district"],
            "province": properties["province"],
            "department": properties["department"],
        }
    else:
        code, label = properties["code"], properties["name"]
        names = {"name": properties["name"], "department": properties["department"]}
    return {
        **names,
        "mapId": str(code),
        "mapLevel": level,
        "mapLabel": label,
        "boundary_quality": properties.get("boundary_quality", ""),
    }


def prepare_features(levels: dict[str, list[dict]]) -> list[dict]:
    prepared = []
    for level, features in levels.items():
        for feature in features:
            geometry = shape(feature["geometry"])
            if not geometry.is_valid:
                geometry = geometry.buffer(0)
            projected = project(geometry)
            properties = tile_properties(level, feature["properties"])
            prepared.append(
                {
                    "properties": properties,
                    "projected": projected,
                    "label": project(geometry.representative_point()),
                }
            )
    return prepared


def tile_range(bounds: tuple[float, float, float, float], zoom: int):
    size = 2 * ORIGIN / (1 << zoom)
    last = (1 << zoom) - 1
    x0 = max(0, int((bounds[0] + ORIGIN) // size))
    x1 = min(last, int((bounds[2] + ORIGIN) // size))
    y0 = max(0, int((ORIGIN - bounds[3]) // size))
    y1 = min(last, int((ORIGIN - bounds[1]) // size))
    return size, range(x0, x1 + 1), range(y0, y1 + 1)


def polygonal_parts(geometry):
    return [
        part
        for part in shapely.get_parts(geometry)
        if part.geom_type in POLYGONAL and not part.is_empty
    ]


def build_tiles(prepared: list[dict]) -> dict[tuple[int, int, int], dict]:
    tiles: dict[tuple[int, int, int], dict] = defaultdict(
        lambda: {"boundaries": [], "labels": []}
    )
    for zoom in range(MIN_ZOOM, MAX_ZOOM + 1):
        size = 2 * ORIGIN / (1 << zoom)
        tolerance = size / EXTENT * (1.5 if zoom < MAX_ZOOM else 0.25)
        for item in prepared:
            geometry = item["projected"].simplify(tolerance, preserve_topology=True)
            if geometry.is_empty:
                geometry = item["projected"]
            minimum_area = (size / EXTENT * 3) ** 2
            parts = [
                shapely.Polygon(
                    part.exterior,
                    [
                        ring
                        for ring in part.interiors
                        if shapely.Polygon(ring).area >= SLIVER_AREA
                    ],
                )
                for part in polygonal_parts(geometry)
                if part.area >= minimum_area
            ] or [max(polygonal_parts(geometry), key=lambda part: part.area)]
            geometry = shapely.MultiPolygon(parts)
            _, columns, rows = tile_range(geometry.bounds, zoom)
            for x in columns:
                for y in rows:
                    left = -ORIGIN + x * size
                    top = ORIGIN - y * size
                    margin = size * TILE_BUFFER
                    clipped = geometry.intersection(
                        box(
                            left - margin,
                            top - size - margin,
                            left + size + margin,
                            top + margin,
                        )
                    )
                    for part in polygonal_parts(clipped):
                        tiles[(zoom, x, y)]["boundaries"].append(
                            {"geometry": part, "properties": item["properties"]}
                        )
            point = item["label"]
            x = min(int((point.x + ORIGIN) // size), (1 << zoom) - 1)
            y = min(int((ORIGIN - point.y) // size), (1 << zoom) - 1)
            tiles[(zoom, x, y)]["labels"].append(
                {
                    "geometry": point,
                    "properties": {
                        key: item["properties"][key]
                        for key in ("mapId", "mapLevel", "mapLabel")
                    },
                }
            )
    return tiles


def encode_tile(zoom: int, x: int, y: int, layers: dict[str, list]) -> bytes:
    size = 2 * ORIGIN / (1 << zoom)
    left = -ORIGIN + x * size
    top = ORIGIN - y * size
    payload = mapbox_vector_tile.encode(
        [
            {"name": name, "features": features}
            for name, features in layers.items()
            if features
        ],
        default_options={
            "quantize_bounds": (left, top - size, left + size, top),
            "extents": EXTENT,
        },
    )
    return gzip.compress(payload, mtime=0)


def write_pmtiles(
    tiles: dict, target: Path, bounds: tuple[float, float, float, float]
) -> None:
    west, south, east, north = bounds
    ordered = sorted(tiles, key=lambda key: zxy_to_tileid(*key))
    with write(str(target)) as writer:
        for zoom, x, y in ordered:
            writer.write_tile(
                zxy_to_tileid(zoom, x, y), encode_tile(zoom, x, y, tiles[(zoom, x, y)])
            )
        writer.finalize(
            {
                "tile_type": TileType.MVT,
                "tile_compression": Compression.GZIP,
                "min_lon_e7": round(west * 1e7),
                "min_lat_e7": round(south * 1e7),
                "max_lon_e7": round(east * 1e7),
                "max_lat_e7": round(north * 1e7),
                "center_zoom": 4,
                "center_lon_e7": round((west + east) / 2 * 1e7),
                "center_lat_e7": round((south + north) / 2 * 1e7),
            },
            {
                "name": "Límites de Perú",
                "description": "Departamentos, provincias y distritos (INEI)",
                "vector_layers": [
                    {"id": "boundaries", "minzoom": MIN_ZOOM, "maxzoom": MAX_ZOOM},
                    {"id": "labels", "minzoom": MIN_ZOOM, "maxzoom": MAX_ZOOM},
                ],
            },
        )


def rounded(coordinates):
    if isinstance(coordinates[0], (int, float)):
        return [round(value, INDEX_DECIMALS) for value in coordinates]
    return [rounded(child) for child in coordinates]


def index_feature(level: str, feature: dict) -> dict:
    keep = {
        "department": (
            "code",
            "name",
            "department",
            "departmentCode",
            "boundary_quality",
        ),
        "province": (
            "code",
            "name",
            "department",
            "departmentCode",
            "provinceCode",
            "boundary_quality",
        ),
        "district": (
            "ubigeo",
            "district",
            "province",
            "department",
            "boundary_quality",
        ),
    }[level]
    geometry = shape(feature["geometry"])
    if not geometry.is_valid:
        geometry = geometry.buffer(0)
    simple = geometry.simplify(
        INDEX_TOLERANCE if level == "district" else INDEX_TOLERANCE * 2,
        preserve_topology=True,
    )
    if simple.is_empty:
        simple = geometry
    return {
        "type": "Feature",
        "properties": {
            key: feature["properties"][key]
            for key in keep
            if key in feature["properties"]
        },
        "geometry": {
            "type": mapping(simple)["type"],
            "coordinates": rounded(mapping(simple)["coordinates"]),
        },
    }


def build_index(levels: dict[str, list[dict]]) -> dict:
    return {
        "metadata": {
            "department_count": len(levels["department"]),
            "province_count": len(levels["province"]),
            "district_count": len(levels["district"]),
        },
        "departments": {
            "features": [index_feature("department", f) for f in levels["department"]]
        },
        "provinces": {
            "features": [index_feature("province", f) for f in levels["province"]]
        },
        "districts": {
            "features": [index_feature("district", f) for f in levels["district"]]
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tiles", type=Path, default=ASSETS / "limites.pmtiles")
    parser.add_argument("--index", type=Path, default=ASSETS / "boundaries_index.json")
    arguments = parser.parse_args()

    levels = load_levels()
    arguments.index.write_text(
        json.dumps(build_index(levels), ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    prepared = prepare_features(levels)
    west, south, east, north = shapely.unary_union(
        [shape(f["geometry"]) for f in levels["department"]]
    ).bounds
    tiles = build_tiles(prepared)
    if arguments.tiles.exists():
        arguments.tiles.unlink()
    write_pmtiles(tiles, arguments.tiles, (west, south, east, north))
    print(
        f"{len(tiles)} teselas en {arguments.tiles} "
        f"({arguments.tiles.stat().st_size / 1e6:.1f} MB); "
        f"índice {arguments.index.stat().st_size / 1e6:.1f} MB."
    )


if __name__ == "__main__":
    main()
