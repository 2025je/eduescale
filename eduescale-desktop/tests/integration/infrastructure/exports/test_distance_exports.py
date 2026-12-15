import json
import re
import sqlite3
from contextlib import closing
from importlib.resources import files

import pytest
from eduescale_contracts.eduescale.origin import BaseDistrict
from jsonschema import Draft202012Validator
from openpyxl import load_workbook

from eduescale.application.exports.options import ExportOptions
from eduescale.infrastructure.exports import distances as distance_module
from eduescale.infrastructure.exports.distances import distance_rows
from eduescale.infrastructure.exports.eduescale import export_eduescale
from eduescale.infrastructure.exports.excel import export_excel
from eduescale.infrastructure.exports.pdf import _PdfRenderer, export_pdf


@pytest.fixture
def dataset(tmp_path):
    path = tmp_path / "schools.sqlite3"
    with closing(sqlite3.connect(path)) as database:
        database.execute(
            "CREATE TABLE records(region TEXT, province TEXT, district TEXT, payload TEXT)"
        )
        schools = [
            ("Lejano", "01", -12.0, -76.0, "primaria"),
            ("Cercano", "02", -12.0, -77.0, "primaria"),
            ("Cercano", "02", -12.0, -77.0, "secundaria"),
            ("Sin coordenadas", "03", None, None, "primaria"),
        ]
        for name, code, lat, lon, level in schools:
            item = {
                "nombre": name,
                "codigo_local": code,
                "latitud": lat,
                "longitud": lon,
                "nivel": level,
                "gestion": "publica",
                "direccion": "",
                "localidad": "",
                "cp": "",
                "turno": "",
                "alumnos": 1,
                "secciones": 1,
            }
            database.execute(
                "INSERT INTO records VALUES (?, ?, ?, ?)",
                ("Lima", "Lima", "Lima", json.dumps(item)),
            )
        database.commit()
    return path


@pytest.fixture
def options():
    return ExportOptions(
        BaseDistrict(
            nombre="Lima · Lima · Lima",
            latitud=-12,
            longitud=-77,
            criterio="Plaza de Armas",
        ),
        "straight",
        "auto",
    )


def test_distance_ranking_is_shared_by_excel_and_pdf(
    dataset, options, tmp_path, mocker
):
    excel = tmp_path / "schools.xlsx"
    pdf = tmp_path / "schools.pdf"
    export_excel(dataset, excel, options=options)
    workbook = load_workbook(excel, read_only=True)
    try:
        rows = list(workbook["Distancias"].values)
        assert [row[3] for row in rows[2:]] == ["Cercano", "Lejano", "Sin coordenadas"]
        assert rows[2][5] == pytest.approx(0)
        assert rows[3][5] > rows[2][5]
        assert rows[4][5:] == (None, "Sin coordenadas")
    finally:
        workbook.close()

    captured = []
    original = _PdfRenderer._draw_row

    def record_row(renderer, values, *args, **kwargs):
        if (
            len(values) == 7
            and values[0] == "Lima"
            and values[6] in ("Disponible", "Sin coordenadas", "Sin ruta vial")
        ):
            captured.append(tuple(values))
        original(renderer, values, *args, **kwargs)

    mocker.patch.object(_PdfRenderer, "_draw_row", record_row)
    export_pdf(dataset, pdf, options=options)
    assert [row[3] for row in captured] == ["Cercano", "Lejano", "Sin coordenadas"]
    assert captured[-1][5:] == ("—", "Sin coordenadas")


def test_pdf_distance_list_comes_after_all_school_details(
    dataset, options, tmp_path, mocker
):
    with closing(sqlite3.connect(dataset)) as database:
        database.execute(
            "INSERT INTO records SELECT region, province, district, payload FROM records"
        )
        for _ in range(5):
            database.execute(
                "INSERT INTO records SELECT region, province, district, payload FROM records"
            )
        database.commit()

    events = []
    draw_row = _PdfRenderer.draw_row
    draw_distances = _PdfRenderer.draw_distances

    def record_detail(renderer, *args, **kwargs):
        draw_row(renderer, *args, **kwargs)
        events.append(("detail", renderer.page_number))

    def record_distances(renderer, *args, **kwargs):
        events.append(("distances", renderer.page_number))
        draw_distances(renderer, *args, **kwargs)

    mocker.patch.object(_PdfRenderer, "draw_row", record_detail)
    mocker.patch.object(_PdfRenderer, "draw_distances", record_distances)
    export_pdf(dataset, tmp_path / "schools.pdf", options=options)

    assert sum(kind == "detail" for kind, _ in events) == 256
    assert events[-1][0] == "distances"
    assert events[-2][0] == "detail"
    assert events[-2][1] > 1


def test_pdf_distance_list_starts_on_a_new_page(dataset, options, tmp_path, mocker):
    detail_pages = []
    title_pages = []
    draw_detail = _PdfRenderer.draw_row
    draw_cell_row = _PdfRenderer._draw_row

    def record_detail(renderer, *args, **kwargs):
        draw_detail(renderer, *args, **kwargs)
        detail_pages.append(renderer.page_number)

    def record_cell_row(renderer, values, *args, **kwargs):
        if len(values) == 1 and str(values[0]).startswith("Distancias desde "):
            title_pages.append(renderer.page_number)
        draw_cell_row(renderer, values, *args, **kwargs)

    mocker.patch.object(_PdfRenderer, "draw_row", record_detail)
    mocker.patch.object(_PdfRenderer, "_draw_row", record_cell_row)
    export_pdf(dataset, tmp_path / "schools.pdf", options=options)
    assert title_pages == [detail_pages[-1] + 1]


def test_empty_pdf_does_not_add_a_distance_page(dataset, options, tmp_path, mocker):
    with closing(sqlite3.connect(dataset)) as database:
        database.execute("DELETE FROM records")
        database.commit()
    new_page = mocker.spy(_PdfRenderer, "_next_page")
    export_pdf(dataset, tmp_path / "empty.pdf", options=options)
    new_page.assert_not_called()


def test_pdf_distance_pages_are_portrait_after_landscape_details(
    dataset, options, tmp_path, mocker
):
    with closing(sqlite3.connect(dataset)) as database:
        payload = json.loads(
            database.execute("SELECT payload FROM records").fetchone()[0]
        )
        for index in range(150):
            payload.update(nombre=f"Colegio {index}", codigo_local=f"{index:05}")
            database.execute(
                "INSERT INTO records VALUES (?, ?, ?, ?)",
                ("Lima", "Lima", "Lima", json.dumps(payload)),
            )
        database.commit()

    detail_pages = set()
    distance_pages = set()
    header_pages = set()
    original_detail = _PdfRenderer.draw_row
    original_cells = _PdfRenderer._draw_row

    def record_detail(renderer, *args, **kwargs):
        original_detail(renderer, *args, **kwargs)
        detail_pages.add(renderer.page_number)

    def record_cells(renderer, values, *args, **kwargs):
        if values == distance_module.DISTANCE_HEADERS:
            header_pages.add(renderer.page_number)
        if len(values) == 7 and values[-1] in (
            "Disponible",
            "Sin coordenadas",
            "Sin ruta vial",
        ):
            distance_pages.add(renderer.page_number)
            assert sum(kwargs["widths"]) <= renderer.page_rect.width() + 0.01
        original_cells(renderer, values, *args, **kwargs)
        assert renderer.y <= renderer.content_bottom

    mocker.patch.object(_PdfRenderer, "draw_row", record_detail)
    mocker.patch.object(_PdfRenderer, "_draw_row", record_cells)
    output = tmp_path / "schools.pdf"
    export_pdf(dataset, output, options=options)
    boxes = re.findall(rb"/MediaBox\s*\[([^]]+)\]", output.read_bytes())
    sizes = [tuple(map(float, box.split())) for box in boxes]
    assert len(distance_pages) > 1
    assert min(distance_pages) == max(detail_pages) + 1
    assert all(sizes[page - 1][2] > sizes[page - 1][3] for page in detail_pages)
    assert all(sizes[page - 1][2] < sizes[page - 1][3] for page in distance_pages)
    assert header_pages == distance_pages
    assert distance_pages == set(range(min(distance_pages), len(sizes) + 1))


def test_road_ranking_retries_unreachable_matrix_results(
    dataset, options, tmp_path, mocker
):
    graph = tmp_path / "peru.tar"
    graph.touch()
    road_options = ExportOptions(options.origin, "road", "pedestrian", graph)

    def matrix(_graph, _origin, destinations, _transport, _cancelled, **_kwargs):
        if len(destinations) > 1:
            return [None] * len(destinations)
        return [(2.5, 600)] if destinations[0][1] == -77.0 else [None]

    mocker.patch.object(distance_module, "road_metrics_many", side_effect=matrix)
    with closing(sqlite3.connect(dataset)) as database:
        rows = list(distance_rows(database, road_options))
    assert [(row[3], row[5], row[6]) for row in rows] == [
        ("Cercano", 2.5, "Disponible"),
        ("Lejano", None, "Sin ruta vial"),
        ("Sin coordenadas", None, "Sin coordenadas"),
    ]


@pytest.mark.parametrize("version", [1, 2])
def test_eduescale_optionally_persists_base_district(
    dataset, options, tmp_path, version
):
    if version == 2:
        with closing(sqlite3.connect(dataset)) as database:
            database.execute(
                "UPDATE records SET payload=json_set(payload, '$.nivel', 'inicial')"
            )
            database.commit()
    path = tmp_path / "schools.eduescale"
    export_eduescale(dataset, path, origin=options.origin)
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["version"] == version
    schema_path = files("eduescale_contracts.eduescale").joinpath(
        "schemas", f"eduescale-v{version}.schema.json"
    )
    validator = Draft202012Validator(
        json.loads(schema_path.read_text(encoding="utf-8"))
    )
    validator.validate(document)
    assert document["distrito_base"] == options.origin.model_dump()
    export_eduescale(dataset, path)
    document = json.loads(path.read_text(encoding="utf-8"))
    validator.validate(document)
    assert "distrito_base" not in document
