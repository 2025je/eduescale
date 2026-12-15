import json
import sqlite3
from contextlib import closing

from openpyxl import load_workbook

from eduescale.infrastructure.exports.excel import MULTILEVEL_HEADERS, export_excel
from eduescale.infrastructure.exports.pdf import _PdfRenderer, export_pdf


def _database(path, records):
    with closing(sqlite3.connect(path)) as database:
        database.execute(
            "CREATE TABLE records "
            "(region TEXT, province TEXT, district TEXT, payload TEXT)"
        )
        database.executemany(
            "INSERT INTO records VALUES (?, ?, ?, ?)",
            [
                (region, province, district, json.dumps(item))
                for region, province, district, item in records
            ],
        )
        database.commit()


def _school(name, level, code="000123", management="publica"):
    return {
        "nombre": name,
        "direccion": "",
        "localidad": "",
        "cp": "",
        "turno": "",
        "alumnos": 1,
        "secciones": 1,
        "nivel": level,
        "gestion": management,
        "codigo_local": code,
    }


def test_multilevel_summary_in_pdf_and_excel(tmp_path, mocker):
    database_path = tmp_path / "schools.sqlite3"
    excel_path = tmp_path / "schools.xlsx"
    pdf_path = tmp_path / "schools.pdf"
    location = ("Loreto", "Maynas", "Iquitos")
    other_location = ("Loreto", "Maynas", "Punchana")
    _database(
        database_path,
        [
            (*location, _school("Colegio A", "primaria")),
            (*location, _school("Colegio A", "secundaria")),
            (*location, _school("Colegio A", "primaria")),
            (*location, _school("Colegio B", "primaria")),
            (*location, _school("Colegio A", "inicial", management="privada")),
            (*other_location, _school("Colegio A", "inicial")),
            (*location, _school("Sin código", "primaria", code="")),
            (*location, _school("Sin código", "secundaria", code="")),
            (*other_location, _school("Colegio C", "inicial", code="000456")),
            (*other_location, _school("Colegio C", "primaria", code="000456")),
        ],
    )

    expected = [
        (
            "Loreto",
            "Maynas",
            "Iquitos",
            "000123",
            "Colegio A",
            "Pública",
            "Primaria, Secundaria",
        ),
        (
            "Loreto",
            "Maynas",
            "Punchana",
            "000456",
            "Colegio C",
            "Pública",
            "Inicial, Primaria",
        ),
    ]
    export_excel(database_path, excel_path)
    workbook = load_workbook(excel_path, read_only=True)
    try:
        assert list(workbook["Varios niveles"].values) == [
            MULTILEVEL_HEADERS,
            *expected,
        ]
        assert "Iquitos - Maynas - Loreto" in workbook.sheetnames
        assert "Punchana - Maynas - Loreto" in workbook.sheetnames
    finally:
        workbook.close()

    rows = []
    original = _PdfRenderer._draw_row

    def record_row(renderer, values, *args, **kwargs):
        rows.append(tuple(values))
        original(renderer, values, *args, **kwargs)

    mocker.patch.object(_PdfRenderer, "_draw_row", record_row)
    export_pdf(database_path, pdf_path)
    title = ("Colegios con varios niveles (datos exportados)",)
    assert pdf_path.read_bytes().startswith(b"%PDF-")
    assert rows.index(title) < rows.index(MULTILEVEL_HEADERS)
    for row in expected:
        assert rows.count(row) == 1
        assert rows.index(row) > rows.index(MULTILEVEL_HEADERS)
    assert rows.index(expected[-1]) < next(
        index
        for index, row in enumerate(rows)
        if isinstance(row[0], str) and row[0].startswith("Nivel:")
    )


def test_multilevel_summary_absent_without_identifiable_multilevel_schools(
    tmp_path, mocker
):
    database_path = tmp_path / "schools.sqlite3"
    excel_path = tmp_path / "schools.xlsx"
    pdf_path = tmp_path / "schools.pdf"
    location = ("Loreto", "Maynas", "Iquitos")
    _database(
        database_path,
        [
            (*location, _school("Colegio A", "primaria")),
            (*location, _school("Sin código", "primaria", code="")),
            (*location, _school("Sin código", "secundaria", code="")),
        ],
    )
    export_excel(database_path, excel_path)
    workbook = load_workbook(excel_path, read_only=True)
    try:
        assert "Varios niveles" not in workbook.sheetnames
    finally:
        workbook.close()

    rows = []
    original = _PdfRenderer._draw_row

    def record_row(renderer, values, *args, **kwargs):
        rows.append(tuple(values))
        original(renderer, values, *args, **kwargs)

    mocker.patch.object(_PdfRenderer, "_draw_row", record_row)
    export_pdf(database_path, pdf_path)
    assert MULTILEVEL_HEADERS not in rows


def test_multilevel_pdf_summary_paginates_without_losing_rows(tmp_path, mocker):
    database_path = tmp_path / "schools.sqlite3"
    pdf_path = tmp_path / "schools.pdf"
    location = ("Loreto", "Maynas", "Iquitos")
    _database(
        database_path,
        [
            (*location, _school(f"Colegio {index:03}", level, code=f"{index:06}"))
            for index in range(90)
            for level in ("primaria", "secundaria")
        ],
    )
    pages = []
    original = _PdfRenderer._draw_row

    def record_row(renderer, values, font, fill, flags, **kwargs):
        if len(values) == len(MULTILEVEL_HEADERS) and values[0] == "Loreto":
            height = renderer._row_height(values, font, kwargs.get("widths"))
            assert renderer.y + height <= renderer.content_bottom
            pages.append((renderer.page_number, values[4]))
        original(renderer, values, font, fill, flags, **kwargs)

    mocker.patch.object(_PdfRenderer, "_draw_row", record_row)
    export_pdf(database_path, pdf_path)
    assert len(pages) == 90
    assert len({page for page, _name in pages}) > 1
    assert {name for _page, name in pages} == {
        f"Colegio {index:03}" for index in range(90)
    }
