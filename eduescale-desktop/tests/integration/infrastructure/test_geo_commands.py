import json

import pytest
from typer.testing import CliRunner

from scripts.geo import build_district_map

runner = CliRunner()


@pytest.mark.parametrize("custom_hierarchy", [False, True])
def test_district_command_writes_outputs(tmp_path, monkeypatch, custom_hierarchy):
    source = tmp_path / "districts.gpkg"
    output = tmp_path / "nested" / "districts.json"
    data = {"metadata": {"coverage_count": 1}}
    hierarchy = {"metadata": {"department_count": 1, "province_count": 1}}
    monkeypatch.setattr(build_district_map, "build_map_data", lambda path: data)
    monkeypatch.setattr(
        build_district_map, "build_hierarchy_data", lambda value: hierarchy
    )

    arguments = [str(source), "--output", str(output)]
    hierarchy_path = output.with_name("districts_map_hierarchy.json")
    if custom_hierarchy:
        hierarchy_path = tmp_path / "custom" / "hierarchy.json"
        arguments.extend(["--hierarchy-output", str(hierarchy_path)])
    result = runner.invoke(build_district_map.app, arguments)

    assert result.exit_code == 0, result.output
    assert json.loads(output.read_text(encoding="utf-8")) == data
    assert json.loads(hierarchy_path.read_text(encoding="utf-8")) == hierarchy
    assert "Escritos 1 UBIGEO" in result.stdout


def test_district_command_requires_geopackage():
    result = runner.invoke(build_district_map.app, [])

    assert result.exit_code == 2
    assert "geopackage" in result.output.lower()


def test_district_command_help_lists_options():
    result = runner.invoke(build_district_map.app, ["--help"])

    assert result.exit_code == 0
    assert "--output" in result.output
    assert "--hierarchy-output" in result.output


def test_boundary_command_honors_output_paths(tmp_path, monkeypatch):
    from shapely.geometry import box, mapping

    from scripts.geo import build_boundary_tiles

    tiles_path = tmp_path / "boundaries.pmtiles"
    index = tmp_path / "index.json"
    tiles_path.write_bytes(b"old")
    levels = {"department": [{"geometry": mapping(box(0, 0, 1, 1))}]}
    monkeypatch.setattr(build_boundary_tiles, "load_levels", lambda: levels)
    monkeypatch.setattr(build_boundary_tiles, "build_index", lambda value: {"ok": True})
    monkeypatch.setattr(build_boundary_tiles, "prepare_features", lambda value: [])
    monkeypatch.setattr(build_boundary_tiles, "build_tiles", lambda value: {1: b"tile"})

    def write_tiles(tiles, path, bounds):
        assert not path.exists()
        assert tiles == {1: b"tile"}
        assert bounds == (0.0, 0.0, 1.0, 1.0)
        path.write_bytes(b"new")

    monkeypatch.setattr(build_boundary_tiles, "write_pmtiles", write_tiles)

    result = runner.invoke(
        build_boundary_tiles.app,
        ["--tiles", str(tiles_path), "--index", str(index)],
    )

    assert result.exit_code == 0, result.output
    assert tiles_path.read_bytes() == b"new"
    assert json.loads(index.read_text(encoding="utf-8")) == {"ok": True}
    assert "1 teselas" in result.stdout


def test_boundary_command_help_lists_options():
    from scripts.geo import build_boundary_tiles

    result = runner.invoke(build_boundary_tiles.app, ["--help"])

    assert result.exit_code == 0
    assert "Genera los" in result.output
    assert "--tiles" in result.output
    assert "--index" in result.output
