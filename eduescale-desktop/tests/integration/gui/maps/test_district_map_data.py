import gzip
import json
from collections import Counter
from pathlib import Path

import mapbox_vector_tile
import pytest
import shapely
from pmtiles.reader import MmapSource, all_tiles
from PySide6.QtCore import QFile, QIODevice, QResource
from shapely.geometry import Point, shape

from eduescale.gui.adapters.resources import read_resource_bytes
from scripts.geo.build_boundary_tiles import (
    build_index,
    build_tiles,
    encode_tile,
    load_levels,
    prepare_features,
)
from scripts.geo.record_provenance import build_provenance
from scripts.maintenance import compile_resources

MAP_DATA_PATH = (
    Path(__file__).parents[4] / "eduescale" / "gui" / "assets" / "districts_map.json"
)
HIERARCHY_DATA_PATH = MAP_DATA_PATH.with_name("districts_map_hierarchy.json")
ESCALE_CODES_PATH = Path(__file__).parents[3] / "data" / "escale_district_codes.txt"
MAPLIBRE_ASSETS_PATH = (
    Path(__file__).parents[4] / "eduescale" / "gui" / "assets" / "maplibre"
)
GENERATED_MAP_PATH = Path(__file__).parents[4] / ".map-build"


def _tile_geometries(data):
    features = Counter()
    for name, layer in mapbox_vector_tile.decode(data).items():
        for feature in layer["features"]:
            properties = feature["properties"]
            geometry = shapely.normalize(shape(feature["geometry"]))
            features[
                (name, properties["mapLevel"], properties["mapId"], geometry.wkb)
            ] += 1
    return features


@pytest.mark.filterwarnings(
    r"ignore:The 'shapely\.ops\.transform\(\)' function is deprecated:DeprecationWarning:mapbox_vector_tile\.encoder"
)
def test_tile_geometry_comparison_rejects_moved_polygon():
    def tile(x):
        return {
            "boundaries": [
                {
                    "geometry": shape(
                        {
                            "type": "Polygon",
                            "coordinates": [
                                [[x, 0], [x + 10, 0], [x + 10, 10], [x, 10], [x, 0]]
                            ],
                        }
                    ),
                    "properties": {"mapLevel": "district", "mapId": "123456"},
                }
            ]
        }

    original = gzip.decompress(encode_tile(10, 512, 512, tile(0)))
    moved = gzip.decompress(encode_tile(10, 512, 512, tile(500)))
    assert _tile_geometries(original) != _tile_geometries(moved)


@pytest.mark.filterwarnings(
    r"ignore:The 'shapely\.ops\.transform\(\)' function is deprecated:DeprecationWarning:mapbox_vector_tile\.encoder"
)
def test_all_tile_geometries_match_original_boundaries():
    expected = build_tiles(prepare_features(load_levels()))
    with MAP_DATA_PATH.with_name("limites.pmtiles").open("rb") as tiles:
        for tile_id, data in all_tiles(MmapSource(tiles)):
            assert tile_id in expected, f"Tesela inesperada: {tile_id}"
            reference = gzip.decompress(encode_tile(*tile_id, expected.pop(tile_id)))
            assert _tile_geometries(gzip.decompress(data)) == _tile_geometries(
                reference
            ), f"Geometría distinta en tesela {tile_id}"
    assert not expected, f"Faltan teselas: {list(expected)[:10]}"


def test_geographic_provenance_matches_bundled_artifacts():
    assets = MAP_DATA_PATH.parent
    provenance = json.loads(
        (assets / "geographic_provenance.json").read_text(encoding="utf-8")
    )
    assert provenance == build_provenance(assets, provenance["registered_at"])
    assert (
        json.loads(read_resource_bytes("assets/geographic_provenance.json"))
        == provenance
    )


def test_every_district_has_a_plaza_inside_peru_and_is_bundled():
    plazas = json.loads(
        MAP_DATA_PATH.with_name("district_plazas.json").read_text(encoding="utf-8")
    )["districts"]
    districts = json.loads(MAP_DATA_PATH.read_text(encoding="utf-8"))["features"]

    assert set(plazas) == {f["properties"]["ubigeo"] for f in districts}
    assert all(-82 < lon < -68 and -19 < lat < 0.1 for lon, lat, _ in plazas.values())
    for feature in districts:
        lon, lat, kind = plazas[feature["properties"]["ubigeo"]]
        assert kind in (0, 1, 2)
        assert shape(feature["geometry"]).covers(Point(lon, lat))
    assert json.loads(read_resource_bytes("assets/district_plazas.json"))["districts"]


def test_resource_compilation_embeds_newly_generated_scripts(tmp_path, monkeypatch):
    scripts = (
        "map-styles.js",
        "map-boundaries.js",
        "map-layers.js",
        "map-schools.js",
        "map-travel.js",
        "map.js",
    )

    def generate_scripts(directory):
        map_directory = directory / "map"
        map_directory.mkdir()
        for script in scripts:
            (map_directory / script).write_bytes(f"new {script}".encode())
        (directory / "eduescale-geo.js").write_bytes(b"new turf")

    monkeypatch.setattr(compile_resources, "_compile_javascript", generate_scripts)
    monkeypatch.setattr(compile_resources, "build_notices", dict)
    output = tmp_path / "resources.rcc"
    repeated_output = tmp_path / "resources-repeated.rcc"
    compile_resources.compile_resources(output)
    compile_resources.compile_resources(repeated_output)
    assert output.read_bytes() == repeated_output.read_bytes()

    root = "/test-generated-map"
    assert QResource.registerResource(str(output), root)
    try:
        for alias, expected in [
            *((f"generated/{script}", f"new {script}".encode()) for script in scripts),
            ("vendor/turf/eduescale-geo.js", b"new turf"),
        ]:
            resource = QFile(f":{root}/eduescale/gui/assets/maplibre/{alias}")
            assert resource.open(QIODevice.OpenModeFlag.ReadOnly)
            assert bytes(resource.readAll()) == expected
            resource.close()
            del resource
    finally:
        assert QResource.unregisterResource(str(output), root)


def test_district_map_covers_the_verified_escale_catalog():
    map_data = json.loads(MAP_DATA_PATH.read_text(encoding="utf-8"))
    map_codes = {feature["properties"]["ubigeo"] for feature in map_data["features"]}
    escale_codes = {
        line.strip()
        for line in ESCALE_CODES_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }

    assert map_data["metadata"]["official_district_count"] == 1890
    assert map_data["metadata"]["coverage_count"] == 1892
    assert len(map_codes) == 1892
    assert map_codes == escale_codes


def test_derived_districts_are_identified_and_have_closed_boundaries():
    map_data = json.loads(MAP_DATA_PATH.read_text(encoding="utf-8"))
    derived = {
        feature["properties"]["ubigeo"]: feature
        for feature in map_data["features"]
        if feature["properties"]["boundary_quality"] != "official"
    }

    assert set(derived) == {"130112", "160405"}
    assert derived["130112"]["properties"]["boundary_source"] == "Ley 31644 (2022)"
    assert derived["160405"]["properties"]["boundary_source"] == "Ley 32403 (2025)"
    for feature in derived.values():
        for polygon in feature["geometry"]["coordinates"]:
            for ring in polygon:
                assert len(ring) >= 4
                assert ring[0] == ring[-1]


def test_hierarchy_map_covers_all_departments_and_provinces():
    map_data = json.loads(MAP_DATA_PATH.read_text(encoding="utf-8"))
    hierarchy = json.loads(HIERARCHY_DATA_PATH.read_text(encoding="utf-8"))
    departments = hierarchy["departments"]["features"]
    provinces = hierarchy["provinces"]["features"]
    map_department_names = {
        feature["properties"]["ubigeo"][:2]: feature["properties"]["department"]
        for feature in map_data["features"]
    }
    department_names = {
        feature["properties"]["code"]: feature["properties"]["name"]
        for feature in departments
    }
    department_codes = {feature["properties"]["code"] for feature in departments}
    province_codes = {feature["properties"]["code"] for feature in provinces}

    assert hierarchy["metadata"] == {
        "department_count": 25,
        "province_count": 196,
    }
    assert len(department_codes) == 25
    assert len(province_codes) == 196
    assert department_names["02"] == "ÁNCASH"
    assert department_names["03"] == "APURÍMAC"
    assert department_names["10"] == "HUÁNUCO"
    assert department_names["12"] == "JUNÍN"
    assert department_names["22"] == "SAN MARTÍN"
    assert map_department_names == department_names
    assert all(
        feature["properties"]["departmentCode"] in department_codes
        for feature in provinces
    )
    assert all(
        feature["properties"]["ubigeo"][:2] in department_codes
        and feature["properties"]["ubigeo"][:4] in province_codes
        for feature in map_data["features"]
    )


def test_boundary_index_and_tiles_cover_every_boundary():
    map_data = json.loads(MAP_DATA_PATH.read_text(encoding="utf-8"))
    hierarchy = json.loads(HIERARCHY_DATA_PATH.read_text(encoding="utf-8"))
    index = json.loads(
        MAP_DATA_PATH.with_name("boundaries_index.json").read_text(encoding="utf-8")
    )

    assert {f["properties"]["ubigeo"] for f in index["districts"]["features"]} == {
        f["properties"]["ubigeo"] for f in map_data["features"]
    }
    assert {f["properties"]["code"] for f in index["provinces"]["features"]} == {
        f["properties"]["code"] for f in hierarchy["provinces"]["features"]
    }
    assert len(index["departments"]["features"]) == 25
    assert index == build_index(
        {
            "department": hierarchy["departments"]["features"],
            "province": hierarchy["provinces"]["features"],
            "district": map_data["features"],
        }
    )
    header = MAP_DATA_PATH.with_name("limites.pmtiles").read_bytes()[:8]
    assert header == b"PMTiles\x03"
    expected = {
        "department": {
            f["properties"]["code"] for f in hierarchy["departments"]["features"]
        },
        "province": {
            f["properties"]["code"] for f in hierarchy["provinces"]["features"]
        },
        "district": {f["properties"]["ubigeo"] for f in map_data["features"]},
    }
    found = {
        layer: {level: set() for level in expected}
        for layer in ("boundaries", "labels")
    }
    with MAP_DATA_PATH.with_name("limites.pmtiles").open("rb") as tiles:
        for (zoom, _x, _y), blob in all_tiles(MmapSource(tiles)):
            if zoom != 10:
                continue
            for name, layer in mapbox_vector_tile.decode(gzip.decompress(blob)).items():
                for feature in layer["features"]:
                    properties = feature["properties"]
                    found[name][properties["mapLevel"]].add(properties["mapId"])
    assert found == {"boundaries": expected, "labels": expected}


def test_maplibre_uses_unlabeled_basemap_and_centered_boundary_labels():
    map_page = (MAPLIBRE_ASSETS_PATH / "map.html").read_text(encoding="utf-8")
    map_css = (MAPLIBRE_ASSETS_PATH / "map.css").read_bytes()
    scripts = (
        "map-styles.js",
        "map-boundaries.js",
        "map-layers.js",
        "map-schools.js",
        "map-travel.js",
        "map.js",
    )
    map_script = "\n".join(
        (GENERATED_MAP_PATH / "generated" / script).read_text(encoding="utf-8")
        for script in scripts
    )

    assert 'href="vendor/maplibre-gl-js/maplibre-gl.css"' in map_page
    assert 'href="map.css"' in map_page
    assert read_resource_bytes("assets/maplibre/map.css") == map_css
    positions = [map_page.index(f'src="generated/{script}"') for script in scripts]
    assert map_page.index('src="vendor/maplibre-gl-js/maplibre-gl.js"') < positions[0]
    assert positions == sorted(positions)
    for script in scripts:
        assert (
            read_resource_bytes(f"assets/maplibre/generated/{script}")
            == (GENERATED_MAP_PATH / "generated" / script).read_bytes()
        )
    assert (
        read_resource_bytes("assets/maplibre/vendor/turf/eduescale-geo.js")
        == (GENERATED_MAP_PATH / "eduescale-geo.js").read_bytes()
    )
    assert 'fetch("../boundaries_index.json")' in map_script
    assert 'fetch("../limites.pmtiles")' in map_script
    assert '"pmtiles://limites"' in map_script
    assert "https://tiles.openfreemap.org/styles/liberty" in map_script
    for style in ("bright", "positron", "dark", "fiord"):
        assert f"https://tiles.openfreemap.org/styles/{style}" in map_script
    assert "https://tile.openstreetmap.org/{z}/{x}/{y}.png" in map_script
    assert "https://a.tile.opentopomap.org/{z}/{x}/{y}.png" in map_script
    assert (
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
        in map_script
    )
    assert 'type: "raster"' in map_script
    assert "OpenStreetMap</a> contributors" in map_script
    assert "OpenTopoMap</a>" in map_script
    assert "Vantor, Earthstar Geographics, and the GIS User Community" in map_script
    assert "window.setMapStyle = function(styleName)" in map_script
    assert "map.setStyle(mapStyleDefinition(styleConfig))" in map_script
    assert 'layer.type === "symbol"' in map_script
    assert '"fill-opacity": [' in map_script
    assert '["boolean", ["feature-state", "selected"], false]' in map_script
    assert "0.5" in map_script
    assert 'id: "boundary-labels"' in map_script
    assert '"text-field": ["get", "mapLabel"]' in map_script
    assert 'id: "school-level-icons"' in map_script
    assert '"text-field": ["get", "nivelGlifos"]' in map_script
    assert 'gestionTipo: location.gestionTipo || "desconocida"' in map_script
    assert '"parroquial"' in map_script
    assert '"text-halo-color": "#FFFFFF"' in map_script
    assert 'properties.mapLabel = level === "district"' in map_script
    assert "setMapView: boundaryController.setMapView" in map_script
    for asset in ("maplibre-gl.js", "maplibre-gl.css", "LICENSE.txt"):
        relative_path = f"vendor/maplibre-gl-js/{asset}"
        assert (
            read_resource_bytes(f"assets/maplibre/{relative_path}")
            == (MAPLIBRE_ASSETS_PATH / relative_path).read_bytes()
        )
