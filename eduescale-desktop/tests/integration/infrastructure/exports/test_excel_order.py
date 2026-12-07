import json
import sqlite3
from contextlib import closing

import pytest
from openpyxl import load_workbook

from eduescale.infrastructure.exports.excel import export_excel, google_maps_url
from eduescale.infrastructure.navigation import waze_url


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [
        (None, -77),
        (-12, None),
        (91, -77),
        (-12, -181),
        (float("nan"), -77),
        (-12, float("inf")),
        (True, -77),
        (-12, False),
        ("-12", -77),
    ],
)
def test_google_maps_url_is_empty_without_valid_coordinates(latitude, longitude):
    assert google_maps_url({"latitud": latitude, "longitud": longitude}) is None
    assert waze_url({"latitud": latitude, "longitud": longitude}) is None


def test_navigation_urls_preserve_coordinate_bounds():
    coordinates = {"latitud": -90, "longitud": 180}
    assert google_maps_url(coordinates) == (
        "https://www.google.com/maps/search/?api=1&query=-90,180"
    )
    assert waze_url(coordinates) == "https://waze.com/ul?ll=-90,180&navigate=yes"


def test_excel_orders_levels_and_management_as_requested(tmp_path):
    database_path = tmp_path / "schools.sqlite3"
    output_path = tmp_path / "schools.xlsx"
    schools = [
        ("inicial", "publica", "A1"),
        ("secundaria", "publica", "A1"),
        ("secundaria", "privada", None),
        ("secundaria", "publica", "A4"),
        ("primaria", "publica", "A1"),
        ("primaria", "privada", None),
        ("primaria", "publica", "A4"),
        ("cetpro", "publica", "A4"),
    ]

    with closing(sqlite3.connect(database_path)) as database:
        database.execute(
            "CREATE TABLE records "
            "(region TEXT, province TEXT, district TEXT, payload TEXT)"
        )
        database.executemany(
            "INSERT INTO records (region, province, district, payload) "
            "VALUES (?, ?, ?, ?)",
            [
                (
                    "Loreto",
                    "Maynas",
                    "Iquitos",
                    json.dumps(
                        {
                            "nombre": f"Colegio {index}",
                            "direccion": "",
                            "localidad": "",
                            "cp": "",
                            "turno": "",
                            "alumnos": 1,
                            "secciones": 1,
                            "nivel": level,
                            "gestion": management,
                            "gestion_dependencia": dependency,
                        }
                    ),
                )
                for index, (level, management, dependency) in enumerate(schools)
            ],
        )
        database.commit()
    export_excel(database_path, output_path)

    workbook = load_workbook(output_path, read_only=True)
    try:
        headings = [
            row
            for row in workbook["Iquitos - Maynas - Loreto"].iter_rows(
                min_col=4,
                max_col=5,
                values_only=True,
            )
            if row[0] and row[0].startswith("Nivel:")
        ]
    finally:
        workbook.close()

    assert headings == [
        ("Nivel: Secundaria", "Gestión: Pública"),
        ("Nivel: Secundaria", "Gestión: Particular"),
        ("Nivel: Secundaria", "Gestión: Parroquial"),
        ("Nivel: Primaria", "Gestión: Pública"),
        ("Nivel: Primaria", "Gestión: Particular"),
        ("Nivel: Primaria", "Gestión: Parroquial"),
        ("Nivel: CETPRO", "Gestión: Parroquial"),
        ("Nivel: Inicial", "Gestión: Pública"),
    ]
