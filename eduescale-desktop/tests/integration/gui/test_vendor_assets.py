import json
from pathlib import Path


def test_maplibre_bundle_matches_version_manifest():
    project_root = Path(__file__).parents[3]
    vendor_directory = (
        project_root
        / "eduescale"
        / "gui"
        / "assets"
        / "maplibre"
        / "vendor"
        / "maplibre-gl-js"
    )
    manifest = json.loads((project_root / "package.json").read_text(encoding="utf-8"))
    version = manifest["devDependencies"]["maplibre-gl"]
    javascript_header = (vendor_directory / "maplibre-gl.js").read_text(
        encoding="utf-8"
    )[:300]

    assert f"blob/v{version}/LICENSE.txt" in javascript_header
    assert (vendor_directory / "maplibre-gl.css").is_file()
    assert (vendor_directory / "LICENSE.txt").is_file()


def test_pmtiles_bundles_match_version_manifest():
    project_root = Path(__file__).parents[3]
    vendor_root = project_root / "eduescale" / "gui" / "assets" / "maplibre" / "vendor"
    manifest = json.loads((project_root / "package.json").read_text(encoding="utf-8"))
    dependencies = manifest["devDependencies"]

    assert dependencies["pmtiles"]
    assert dependencies["@protomaps/basemaps"]
    for directory, bundle in (
        ("pmtiles", "pmtiles.js"),
        ("protomaps-basemaps", "basemaps.js"),
    ):
        assert (vendor_root / directory / bundle).stat().st_size > 1000
        assert (vendor_root / directory / "LICENSE.txt").is_file()


def test_geo_bundle_is_built_from_pinned_turf_packages():
    project_root = Path(__file__).parents[3]
    bundle = (
        project_root
        / "eduescale"
        / "gui"
        / "assets"
        / "maplibre"
        / "vendor"
        / "turf"
        / "eduescale-geo.js"
    )
    dependencies = json.loads(
        (project_root / "package.json").read_text(encoding="utf-8")
    )["devDependencies"]

    assert dependencies["@turf/boolean-intersects"] == dependencies["@turf/bbox"]
    assert "EduescaleGeo" in bundle.read_text(encoding="utf-8")
