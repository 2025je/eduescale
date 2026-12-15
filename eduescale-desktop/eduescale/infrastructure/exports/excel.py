import json
import os
import re
import sqlite3
import warnings
from contextlib import closing
from itertools import chain
from pathlib import Path
from typing import TypedDict

from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import WorkbookAlreadySaved
from openpyxl.worksheet.table import Table, TableColumn, TableStyleInfo
from openpyxl.worksheet.worksheet import Worksheet

from eduescale.application.exports.options import ExportOptions
from eduescale.infrastructure.exports.distances import DISTANCE_HEADERS, distance_rows
from eduescale.infrastructure.exports.files import create_temporary_export_path
from eduescale.infrastructure.exports.multilevel import (
    MultiLevelSchool,
    multi_level_schools,
)
from eduescale.infrastructure.navigation import google_maps_url

HEADERS = (
    "#",
    "Nombre del colegio",
    "Dirección",
    "Localidad",
    "CP",
    "Turno",
    "Alumnos",
    "Secciones",
)
GOOGLE_MAPS_HEADER = "Google Maps"
MULTILEVEL_HEADERS = (
    "Departamento",
    "Provincia",
    "Distrito",
    "Código local",
    "Colegio",
    "Gestión",
    "Niveles incluidos",
)
EXCEL_MAX_ROWS = 1_048_576
EXCEL_LEVEL_LABELS = {
    "inicial": "Inicial",
    "primaria": "Primaria",
    "secundaria": "Secundaria",
    "basica_alternativa": "Básica Alternativa",
    "educacion_especial": "Educación Especial",
    "superior_pedagogica": "Superior Pedagógica",
    "superior_artistica": "Superior Artística",
    "superior_tecnologica": "Superior Tecnológica",
    "cetpro": "CETPRO",
}
MANAGEMENT_LABELS = {
    "publica_directa": "Pública",
    "publica_convenio": "Parroquial",
    "privada": "Particular",
    "publica_sin_detalle": "Pública (sin detalle)",
    "sin_especificar": "No especificada",
}
LEVEL_ORDER_SQL = """
CASE json_extract(payload, '$.nivel')
    WHEN 'secundaria' THEN 0
    WHEN 'primaria' THEN 1
    WHEN 'cetpro' THEN 2
    WHEN 'inicial' THEN 3
    WHEN 'basica_alternativa' THEN 4
    WHEN 'educacion_especial' THEN 5
    WHEN 'superior_pedagogica' THEN 6
    WHEN 'superior_artistica' THEN 7
    WHEN 'superior_tecnologica' THEN 8
    ELSE 9
END
"""
MANAGEMENT_ORDER_SQL = """
CASE
    WHEN json_extract(payload, '$.gestion') = 'publica'
         AND json_extract(payload, '$.gestion_dependencia') IN ('A1', 'A2', 'A3')
        THEN 0
    WHEN json_extract(payload, '$.gestion') = 'privada' THEN 1
    WHEN json_extract(payload, '$.gestion') = 'publica'
         AND json_extract(payload, '$.gestion_dependencia') = 'A4'
        THEN 2
    WHEN json_extract(payload, '$.gestion') = 'publica' THEN 3
    ELSE 4
END
"""
EXCEL_FIELDS = (
    "nombre",
    "direccion",
    "localidad",
    "cp",
    "turno",
    "alumnos",
    "secciones",
)


class _DistrictSheetState(TypedDict):
    worksheet: Worksheet
    current_level: str | None
    current_management: str | None
    table_start_row: int
    sheet_row_count: int
    table_order: int


def export_excel(
    database_path: Path,
    output_path: Path,
    include_google_maps: bool = False,
    *,
    options: ExportOptions | None = None,
) -> None:
    headers = HEADERS + (GOOGLE_MAPS_HEADER,) if include_google_maps else HEADERS
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = create_temporary_export_path(output_path, ".xlsx")
    workbook = Workbook(write_only=True)
    worksheets = []
    used_sheet_names: set[str] = set()
    current_state: _DistrictSheetState | None = None
    current_district = None
    table_number = 0
    workbook_saved = False

    def create_sheet_state(sheet_name: str) -> _DistrictSheetState:
        worksheet = workbook.create_sheet(sheet_name)
        worksheets.append(worksheet)
        worksheet.page_setup.orientation = "landscape"
        worksheet.page_setup.paperSize = Worksheet.PAPERSIZE_A4
        worksheet.page_setup.fitToWidth = 1
        worksheet.page_setup.fitToHeight = 0
        worksheet.sheet_properties.pageSetUpPr.fitToPage = True
        worksheet.page_margins.left = 0.25
        worksheet.page_margins.right = 0.25
        worksheet.page_margins.top = 0.4
        worksheet.page_margins.bottom = 0.4
        for column, width in (
            ("A", 8),
            ("B", 45),
            ("C", 55),
            ("D", 30),
            ("E", 30),
            ("F", 20),
            ("G", 14),
            ("H", 14),
        ):
            worksheet.column_dimensions[column].width = width
        if include_google_maps:
            worksheet.column_dimensions["I"].width = 18
        return {
            "worksheet": worksheet,
            "current_level": None,
            "current_management": None,
            "table_start_row": 0,
            "sheet_row_count": 0,
            "table_order": 0,
        }

    def append_row(state: _DistrictSheetState, values):
        if state["sheet_row_count"] >= EXCEL_MAX_ROWS:
            raise RuntimeError(
                "Las tablas por distrito superan el límite de filas de una hoja de Excel."
            )
        state["worksheet"].append(values)
        state["sheet_row_count"] += 1

    def finish_table(state: _DistrictSheetState):
        nonlocal table_number
        if state["current_level"] is None:
            return
        table_number += 1
        _add_district_table(
            state["worksheet"],
            table_number,
            state["table_start_row"],
            state["sheet_row_count"],
            headers,
        )

    try:
        with closing(sqlite3.connect(database_path)) as database:
            cursor = database.execute(
                f"""
                SELECT region, province, district, payload
                FROM records
                ORDER BY region COLLATE NOCASE,
                         province COLLATE NOCASE,
                         district COLLATE NOCASE,
                         {LEVEL_ORDER_SQL},
                         {MANAGEMENT_ORDER_SQL},
                         rowid
                """
            )
            for region, province, district, payload in cursor:
                item = json.loads(payload)
                level = item.get("nivel")
                if level not in EXCEL_LEVEL_LABELS:
                    raise ValueError(
                        f"Nivel educativo no admitido para Excel: {level!r}."
                    )
                management = management_group(item)

                district_key = (region, province, district)
                if district_key != current_district:
                    if current_state is not None:
                        finish_table(current_state)
                    sheet_name = _district_sheet_name(
                        district, province, region, used_sheet_names
                    )
                    current_state = create_sheet_state(sheet_name)
                    current_district = district_key

                assert current_state is not None
                if (
                    level != current_state["current_level"]
                    or management != current_state["current_management"]
                ):
                    if current_state["current_level"] is not None:
                        finish_table(current_state)
                        append_row(current_state, [])
                    append_row(
                        current_state,
                        _district_heading(
                            current_state["worksheet"],
                            region,
                            province,
                            district,
                            EXCEL_LEVEL_LABELS[level],
                            MANAGEMENT_LABELS[management],
                            len(headers),
                        ),
                    )
                    append_row(
                        current_state,
                        [
                            _safe_cell(current_state["worksheet"], header)
                            for header in headers
                        ],
                    )
                    current_state["table_start_row"] = current_state["sheet_row_count"]
                    current_state["current_level"] = level
                    current_state["current_management"] = management
                    current_state["table_order"] = 0

                current_state["table_order"] += 1
                row = [
                    _safe_cell(
                        current_state["worksheet"], current_state["table_order"]
                    ),
                    *(
                        _safe_cell(current_state["worksheet"], item[field])
                        for field in EXCEL_FIELDS
                    ),
                ]
                if include_google_maps:
                    url = google_maps_url(item)
                    cell = _safe_cell(
                        current_state["worksheet"], "Ver mapa" if url else None
                    )
                    if url:
                        cell.hyperlink = url
                        cell.style = "Hyperlink"
                    row.append(cell)
                append_row(current_state, row)

            with closing(multi_level_schools(database)) as summaries:
                first_summary = next(summaries, None)
                if first_summary is not None:
                    sheet_name = _district_sheet_name(
                        "Varios niveles", "", "", used_sheet_names
                    )
                    worksheet = workbook.create_sheet(sheet_name)
                    worksheets.append(worksheet)
                    for index, width in enumerate(
                        (24, 24, 24, 16, 45, 18, 45), start=1
                    ):
                        worksheet.column_dimensions[
                            get_column_letter(index)
                        ].width = width
                    heading = [
                        _safe_cell(worksheet, header) for header in MULTILEVEL_HEADERS
                    ]
                    for cell in heading:
                        cell.font = Font(bold=True, color="FFFFFF")
                        cell.fill = PatternFill(fill_type="solid", fgColor="1E4D73")
                    worksheet.append(heading)
                    for row_index, school in enumerate(
                        chain((first_summary,), summaries), start=2
                    ):
                        if row_index > EXCEL_MAX_ROWS:
                            raise RuntimeError(
                                "El resumen de varios niveles supera el límite de filas de Excel."
                            )
                        worksheet.append(
                            [
                                _safe_cell(worksheet, value)
                                for value in multilevel_values(school)
                            ]
                        )

            if options is not None:
                sheet_name = _district_sheet_name(
                    "Distancias", "", "", used_sheet_names
                )
                worksheet = workbook.create_sheet(sheet_name)
                worksheets.append(worksheet)
                for index, width in enumerate((24, 24, 24, 45, 16, 18, 22), start=1):
                    worksheet.column_dimensions[get_column_letter(index)].width = width
                method = (
                    "línea recta" if options.distance == "straight" else "carretera"
                )
                if options.distance == "road":
                    method += " (auto)" if options.transport == "auto" else " (a pie)"
                worksheet.append(
                    [
                        _safe_cell(
                            worksheet,
                            f"Origen: {options.origin.nombre} · {method} · {options.origin.criterio}",
                        )
                    ]
                )
                worksheet.append(
                    [_safe_cell(worksheet, value) for value in DISTANCE_HEADERS]
                )
                with closing(distance_rows(database, options)) as distances:
                    for row_index, values in enumerate(distances, start=3):
                        if row_index > EXCEL_MAX_ROWS:
                            raise RuntimeError(
                                "La lista de distancias supera el límite de filas de Excel."
                            )
                        worksheet.append(
                            [_safe_cell(worksheet, value) for value in values]
                        )

        if current_state is None:
            current_state = create_sheet_state("Sin datos")
            append_row(
                current_state,
                [_safe_cell(current_state["worksheet"], header) for header in headers],
            )
        else:
            finish_table(current_state)

        workbook.save(temporary_path)
        workbook_saved = True
        _validate_workbook(temporary_path)
        os.replace(temporary_path, output_path)
    finally:
        if not workbook_saved:
            for worksheet in worksheets:
                try:
                    worksheet.close()
                except WorkbookAlreadySaved:
                    pass
        temporary_path.unlink(missing_ok=True)


def _district_sheet_name(district, province, region, used_names):
    location = " - ".join(
        str(value).strip()
        for value in (district, province, region)
        if value is not None and str(value).strip()
    )
    base = re.sub(r"[\[\]:*?/\\]", "-", location).strip().strip("'") or "Distrito"
    candidate = base[:31].rstrip("'")
    suffix_number = 2
    while candidate.casefold() in used_names:
        suffix = f" ({suffix_number})"
        prefix = base[: 31 - len(suffix)].rstrip("'")
        candidate = f"{prefix}{suffix}"
        suffix_number += 1
    used_names.add(candidate.casefold())
    return candidate


def _safe_cell(worksheet, value):
    cell = WriteOnlyCell(worksheet, value=value)
    if isinstance(value, str) and value.startswith("="):
        cell.data_type = "s"
    return cell


def management_group(item: dict) -> str:
    management = str(item.get("gestion") or "").strip().lower()
    dependency = str(item.get("gestion_dependencia") or "").strip().upper()
    if management == "publica":
        if dependency in {"A1", "A2", "A3"}:
            return "publica_directa"
        if dependency == "A4":
            return "publica_convenio"
        return "publica_sin_detalle"
    if management == "privada":
        return "privada"
    return "sin_especificar"


def multilevel_values(school: MultiLevelSchool) -> tuple[str, ...]:
    management = {"publica": "Pública", "privada": "Particular"}.get(
        school.management, "Sin especificar"
    )
    return (
        school.region,
        school.province,
        school.district,
        school.local_code,
        school.name,
        management,
        ", ".join(EXCEL_LEVEL_LABELS[level] for level in school.levels),
    )


def _district_heading(
    worksheet, region, province, district, level, management, column_count
):
    fill = PatternFill(fill_type="solid", fgColor="1E4D73")
    row = []
    for index, value in enumerate(
        (
            f"Departamento: {region}",
            f"Provincia: {province}",
            f"Distrito: {district}",
            f"Nivel: {level}",
            f"Gestión: {management}",
        )
        + ("",) * (column_count - 5)
    ):
        cell = _safe_cell(worksheet, value)
        if index < 5:
            cell.font = Font(bold=True, color="FFFFFF", size=12)
        cell.fill = fill
        row.append(cell)
    return row


def _add_district_table(worksheet, table_number, start_row, end_row, headers):
    table = Table(
        displayName=f"DistrictTable{table_number:04d}",
        ref=f"A{start_row}:{get_column_letter(len(headers))}{end_row}",
    )
    table.tableColumns = [
        TableColumn(id=index, name=header)
        for index, header in enumerate(headers, start=1)
    ]
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="In write-only mode you must add table columns manually",
            category=UserWarning,
        )
        worksheet.add_table(table)


def _validate_workbook(path: Path) -> None:
    workbook = load_workbook(path, read_only=True)
    try:
        if not workbook.sheetnames:
            raise RuntimeError("El archivo temporal no contiene hojas por distrito.")
    finally:
        workbook.close()
