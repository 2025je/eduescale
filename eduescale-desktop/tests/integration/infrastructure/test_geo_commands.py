import hashlib
import json

import pytest
from rich.text import Text
from typer.testing import CliRunner

from scripts.geo import build_district_map
from scripts.geo.compare_districts import compare_districts

runner = CliRunner()


def district(code, coordinates=None):
    return {
        "type": "Feature",
        "properties": {
            "ubigeo": code,
            "district": f"Distrito {code}",
            "boundary_quality": "official",
        },
        "geometry": {
            "type": "Polygon",
            "coordinates": [coordinates or [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
        },
    }


def collection(*features):
    return {
        "type": "FeatureCollection",
        "metadata": {"coverage_count": len(features)},
        "features": list(features),
    }


def write_baseline(tmp_path):
    baseline = tmp_path / "baseline.json"
    baseline.write_text(json.dumps(collection(district("010101"))), encoding="utf-8")
    return baseline


@pytest.mark.parametrize("custom_hierarchy", [False, True])
def test_district_command_writes_outputs(tmp_path, monkeypatch, custom_hierarchy):
    source = tmp_path / "districts.gpkg"
    source.write_bytes(b"fixture")
    output = tmp_path / "nested" / "districts.json"
    data = collection(district("010101"))
    hierarchy = {"metadata": {"department_count": 1, "province_count": 1}}
    monkeypatch.setattr(build_district_map, "build_map_data", lambda path: data)
    monkeypatch.setattr(
        build_district_map, "build_hierarchy_data", lambda value: hierarchy
    )

    arguments = [
        str(source),
        "--output",
        str(output),
        "--baseline",
        str(write_baseline(tmp_path)),
    ]
    hierarchy_path = output.with_name("districts_map_hierarchy.json")
    if custom_hierarchy:
        hierarchy_path = tmp_path / "custom" / "hierarchy.json"
        arguments.extend(["--hierarchy-output", str(hierarchy_path)])
    result = runner.invoke(build_district_map.app, arguments)

    assert result.exit_code == 0, result.output
    written = json.loads(output.read_text(encoding="utf-8"))
    assert written == data
    assert (
        written["metadata"]["source_sha256"] == hashlib.sha256(b"fixture").hexdigest()
    )
    assert written["metadata"]["official_source_provider"] is None
    assert written["metadata"]["official_source_version"] is None
    assert json.loads(hierarchy_path.read_text(encoding="utf-8")) == hierarchy
    assert "Escritos 1 UBIGEO" in result.stdout
    assert "0 añadidos, 0 eliminados, 0 límites modificados" in result.stdout
    assert (
        json.loads(
            output.with_name("districts_changes.json").read_text(encoding="utf-8")
        )["changed"]
        == []
    )
    report = json.loads(
        output.with_name("districts_changes.json").read_text(encoding="utf-8")
    )
    assert (
        report["baseline_sha256"]
        == hashlib.sha256((tmp_path / "baseline.json").read_bytes()).hexdigest()
    )
    assert report["candidate_sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()


def test_district_command_requires_geopackage():
    result = runner.invoke(build_district_map.app, [])

    assert result.exit_code == 2
    assert "geopackage" in result.output.lower()


@pytest.mark.parametrize("force_color", [False, True])
def test_district_command_help_lists_options(monkeypatch, force_color):
    if force_color:
        monkeypatch.setenv("FORCE_COLOR", "1")
        monkeypatch.setenv("TERM", "xterm")
    else:
        monkeypatch.delenv("FORCE_COLOR", raising=False)
    result = runner.invoke(build_district_map.app, ["--help"])

    assert result.exit_code == 0
    help_text = Text.from_ansi(result.output).plain
    assert "--output" in help_text
    assert "--hierarchy-output" in help_text
    assert "--source-version" in help_text
    assert "--source-date" in help_text


def test_district_command_records_explicit_source(tmp_path, monkeypatch):
    source = tmp_path / "districts.gpkg"
    source.write_bytes(b"fixture")
    output = tmp_path / "districts.json"
    data = collection(district("010101"))
    monkeypatch.setattr(build_district_map, "build_map_data", lambda path: data)
    monkeypatch.setattr(
        build_district_map,
        "build_hierarchy_data",
        lambda value: {"metadata": {"department_count": 1, "province_count": 1}},
    )
    result = runner.invoke(
        build_district_map.app,
        [
            str(source),
            "--output",
            str(output),
            "--baseline",
            str(write_baseline(tmp_path)),
            "--source-provider",
            "INEI",
            "--source-version",
            "2023",
            "--source-url",
            "https://example.test/inei",
            "--source-date",
            "2023-12-31",
        ],
    )
    assert result.exit_code == 0, result.output
    metadata = json.loads(output.read_text(encoding="utf-8"))["metadata"]
    assert metadata["official_source_provider"] == "INEI"
    assert metadata["official_source_version"] == "2023"
    assert metadata["source_date"] == "2023-12-31"
    assert data["features"][0]["properties"]["boundary_source"] == "INEI · 2023"


def test_district_comparison_detects_changes_and_ignores_ring_order():
    old = collection(district("010101"), district("010102"), district("010103"))
    new = collection(
        district("010101", [[1, 1], [1, 0], [0, 0], [0, 1], [1, 1]]),
        district("010102", [[0, 0], [2, 0], [2, 1], [0, 1], [0, 0]]),
        district("010104"),
    )
    result = compare_districts(old, new)
    assert [item["ubigeo"] for item in result["added"]] == ["010104"]
    assert [item["ubigeo"] for item in result["removed"]] == ["010103"]
    assert [item["ubigeo"] for item in result["changed"]] == ["010102"]
    assert result["repaired_invalid_geometries"] == []


def test_district_comparison_reports_invalid_geometries():
    invalid = district("010101", [[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]])
    result = compare_districts(collection(invalid), collection(invalid))
    assert result["changed"] == []
    assert result["repaired_invalid_geometries"] == [
        {"ubigeo": "010101", "capa": "actual"},
        {"ubigeo": "010101", "capa": "candidato"},
    ]


@pytest.mark.parametrize(
    "candidate, message",
    [
        (collection(district("010101"), district("010101")), "duplicado"),
        (collection(district("wrong")), "UBIGEO inválido"),
        (collection(), "no contiene"),
        (collection({**district("010101"), "geometry": None}), "geometría inválida"),
    ],
)
def test_district_comparison_rejects_bad_input(candidate, message):
    with pytest.raises(ValueError, match=message):
        compare_districts(collection(district("010101")), candidate)


def test_district_command_never_overwrites_baseline(tmp_path):
    source = tmp_path / "districts.gpkg"
    source.write_bytes(b"fixture")
    baseline = write_baseline(tmp_path)
    previous = baseline.read_bytes()
    result = runner.invoke(
        build_district_map.app,
        [str(source), "--baseline", str(baseline), "--output", str(baseline)],
    )
    assert result.exit_code != 0
    assert "no reemplazar" in result.output
    assert baseline.read_bytes() == previous


def test_district_command_rejects_bad_candidate_before_writing(tmp_path, monkeypatch):
    source = tmp_path / "districts.gpkg"
    source.write_bytes(b"fixture")
    output = tmp_path / "candidate" / "districts.json"
    monkeypatch.setattr(
        build_district_map,
        "build_map_data",
        lambda path: collection(district("010101"), district("010101")),
    )
    result = runner.invoke(
        build_district_map.app,
        [
            str(source),
            "--baseline",
            str(write_baseline(tmp_path)),
            "--output",
            str(output),
        ],
    )
    assert result.exit_code != 0
    assert isinstance(result.exception, ValueError)
    assert "duplicado" in str(result.exception)
    assert not output.exists()
    assert not output.with_name("districts_changes.json").exists()


def test_district_command_writes_change_report_without_replacing_baseline(
    tmp_path, monkeypatch
):
    source = tmp_path / "districts.gpkg"
    source.write_bytes(b"fixture")
    baseline = write_baseline(tmp_path)
    original = baseline.read_bytes()
    output = tmp_path / "candidate" / "districts.json"
    monkeypatch.setattr(
        build_district_map,
        "build_map_data",
        lambda path: collection(district("010102")),
    )
    monkeypatch.setattr(
        build_district_map,
        "build_hierarchy_data",
        lambda value: {"metadata": {"department_count": 1, "province_count": 1}},
    )
    result = runner.invoke(
        build_district_map.app,
        [str(source), "--baseline", str(baseline), "--output", str(output)],
    )

    assert result.exit_code == 0, result.output
    report = json.loads(
        output.with_name("districts_changes.json").read_text(encoding="utf-8")
    )
    assert [item["ubigeo"] for item in report["added"]] == ["010102"]
    assert [item["ubigeo"] for item in report["removed"]] == ["010101"]
    assert baseline.read_bytes() == original


def test_district_command_rejects_published_asset_output(tmp_path, monkeypatch):
    assets = tmp_path / "assets"
    monkeypatch.setattr(build_district_map, "ASSETS", assets)
    result = runner.invoke(
        build_district_map.app,
        [
            str(tmp_path / "source.gpkg"),
            "--baseline",
            str(write_baseline(tmp_path)),
            "--output",
            str(assets / "districts_map.json"),
        ],
    )
    assert result.exit_code != 0
    assert "recursos publicados" in result.output
    assert not assets.exists()


def test_map_generation_accepts_changed_coverage_and_prefers_official(
    monkeypatch, tmp_path
):
    official = district("130112")
    official["properties"].update(department="LA LIBERTAD", province="TRUJILLO")
    monkeypatch.setattr(
        build_district_map, "official_features", lambda path: [official]
    )

    data = build_district_map.build_map_data(tmp_path / "source.gpkg")

    assert data["metadata"]["official_district_count"] == 1
    assert data["metadata"]["derived_district_count"] == 1
    assert data["metadata"]["coverage_count"] == 2
    assert [feature["properties"]["ubigeo"] for feature in data["features"]].count(
        "130112"
    ) == 1
    assert (
        next(
            feature
            for feature in data["features"]
            if feature["properties"]["ubigeo"] == "130112"
        )["properties"]["boundary_quality"]
        == "official"
    )


def test_district_command_rejects_invalid_source_date(tmp_path):
    result = runner.invoke(
        build_district_map.app,
        [str(tmp_path / "districts.gpkg"), "--source-date", "not-a-date"],
    )
    assert result.exit_code != 0
    assert "AAAA-MM-DD" in result.output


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


@pytest.mark.parametrize("force_color", [False, True])
def test_boundary_command_help_lists_options(monkeypatch, force_color):
    from scripts.geo import build_boundary_tiles

    if force_color:
        monkeypatch.setenv("FORCE_COLOR", "1")
        monkeypatch.setenv("TERM", "xterm")
    else:
        monkeypatch.delenv("FORCE_COLOR", raising=False)
    result = runner.invoke(build_boundary_tiles.app, ["--help"])

    assert result.exit_code == 0
    help_text = Text.from_ansi(result.output).plain
    assert "Genera los" in help_text
    assert "--tiles" in help_text
    assert "--index" in help_text


@pytest.mark.parametrize("timestamp", ["2026-01-01T10:00:00Z", None])
def test_plaza_generation_records_cached_osm_snapshot(tmp_path, monkeypatch, timestamp):
    from scripts.geo import build_district_plazas

    cache = tmp_path / "overpass.json"
    payload = {"elements": []}
    if timestamp is not None:
        payload["osm3s"] = {"timestamp_osm_base": timestamp}
    cache.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(build_district_plazas, "load_districts", lambda path: [])
    output = tmp_path / "plazas.json"
    build_district_plazas.main(tmp_path / "districts.json", output, cache)

    metadata = json.loads(output.read_text(encoding="utf-8"))["metadata"]
    assert metadata["osm_data_timestamp"] == timestamp
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    assert metadata["source_sha256"] == hashlib.sha256(encoded).hexdigest()


def test_provenance_detects_changed_asset(tmp_path):
    from scripts.geo.record_provenance import FILES, build_provenance

    districts = {
        "metadata": {
            "official_source": "https://example.test/distritos",
            "official_source_version": "2023",
        },
        "features": [],
    }
    plazas = {"metadata": {"source": "OpenStreetMap", "generated": "2026-01-01"}}
    for name in FILES:
        (tmp_path / name).write_bytes(b"fixture")
    (tmp_path / FILES[0]).write_text(json.dumps(districts), encoding="utf-8")
    (tmp_path / FILES[4]).write_text(json.dumps(plazas), encoding="utf-8")
    recorded = build_provenance(tmp_path, "2026-01-02")
    assert recorded["sources"]["districts"]["source_date"] is None
    (tmp_path / "limites.pmtiles").write_bytes(b"changed")
    assert build_provenance(tmp_path, "2026-01-02") != recorded
