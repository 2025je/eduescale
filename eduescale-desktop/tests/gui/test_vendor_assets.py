import json
from pathlib import Path


def test_maplibre_bundle_matches_version_manifest():
    project_root = Path(__file__).parents[2]
    vendor_directory = (
        project_root / "eduescale" / "gui" / "assets" / "maplibre" / "vendor"
    )
    manifest = json.loads((project_root / "package.json").read_text(encoding="utf-8"))
    version = manifest["devDependencies"]["maplibre-gl"]
    javascript_header = (vendor_directory / "maplibre-gl.js").read_text(
        encoding="utf-8"
    )[:300]

    assert f"blob/v{version}/LICENSE.txt" in javascript_header
    assert (vendor_directory / "maplibre-gl.css").is_file()
    assert (vendor_directory / "LICENSE.txt").is_file()
