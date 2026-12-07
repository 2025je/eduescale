import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from openpyxl import load_workbook

from eduescale.application.use_cases.export_data import ExportData
from eduescale.gui.adapters.export_runner import ExportRunner
from eduescale.infrastructure.exports.gateway import FilesystemExportGateway


def _create_database(path: Path, record_count: int = 1):
    database = sqlite3.connect(path)
    try:
        database.execute(
            """
            CREATE TABLE records (
                region TEXT NOT NULL,
                province TEXT NOT NULL,
                district TEXT NOT NULL,
                payload TEXT NOT NULL
            )
            """
        )
        database.executemany(
            """
            INSERT INTO records (region, province, district, payload)
            VALUES (?, ?, ?, ?)
            """,
            [
                (
                    "Loreto",
                    "Maynas",
                    "Iquitos",
                    json.dumps(
                        {
                            "nombre": (
                                "Colegio Ejemplo"
                                if index == 0
                                else f"Colegio Ejemplo {index}"
                            ),
                            "direccion": "Av. Principal",
                            "localidad": "Localidad",
                            "cp": "Centro Poblado",
                            "turno": "Mañana",
                            "alumnos": 10,
                            "secciones": 1,
                            "gestion": "publica",
                            "nivel": "primaria",
                            "codigo_local": "000123",
                            "longitud": -77.2,
                            "latitud": -12.1,
                        },
                        ensure_ascii=False,
                    ),
                )
                for index in range(record_count)
            ],
        )
        database.commit()
    finally:
        database.close()


def _run_export(
    qtbot, runner, export_type, database_path, output_path, include_google_maps=False
):
    result = []

    def completed(kind, path):
        result.append(("completed", kind, path))

    def failed(kind, details, file_name):
        result.append(("failed", kind, details, file_name))

    runner.completed.connect(completed)
    runner.failed.connect(failed)
    try:
        with qtbot.waitSignal(runner.completed, timeout=10_000) as signal:
            signal.connect(runner.failed)
            runner.start(
                export_type,
                database_path,
                output_path,
                include_google_maps=include_google_maps,
            )
        assert signal.args == list(result[0][1:])
        return result[0]
    finally:
        runner.completed.disconnect(completed)
        runner.failed.disconnect(failed)


def test_export_runner_reports_failure(tmp_path, mocker, qtbot):
    use_case = mocker.Mock()
    use_case.execute.side_effect = ValueError("datos inválidos")
    runner = ExportRunner(use_case)
    try:
        assert _run_export(
            qtbot, runner, "excel", tmp_path / "schools.sqlite3", tmp_path / "out.xlsx"
        ) == ("failed", "excel", "datos inválidos", "out.xlsx")
    finally:
        runner.shutdown()


def test_export_runner_generates_each_requested_format(tmp_path, qtbot):
    database_path = tmp_path / "schools.sqlite3"
    excel_path = tmp_path / "schools.xlsx"
    eduescale_path = tmp_path / "schools.eduescale"
    pdf_path = tmp_path / "schools.pdf"
    _create_database(database_path, record_count=60)
    runner = ExportRunner(ExportData(FilesystemExportGateway()))

    try:
        assert _run_export(qtbot, runner, "excel", database_path, excel_path) == (
            "completed",
            "excel",
            str(excel_path),
        )
        assert _run_export(
            qtbot, runner, "eduescale", database_path, eduescale_path
        ) == (
            "completed",
            "eduescale",
            str(eduescale_path),
        )
        assert _run_export(qtbot, runner, "pdf", database_path, pdf_path) == (
            "completed",
            "pdf",
            str(pdf_path),
        )

        workbook = load_workbook(excel_path, read_only=True)
        try:
            worksheet = workbook["Iquitos - Maynas - Loreto"]
            assert worksheet["A2"].value == "#"
            assert worksheet["A3"].value == 1
            assert worksheet["B3"].value == "Colegio Ejemplo"
            assert worksheet["A62"].value == 60
            assert len(next(worksheet.iter_rows(min_row=2, max_row=2))) == 8
        finally:
            workbook.close()
        document = json.loads(eduescale_path.read_text(encoding="utf-8"))
        assert document["colegios"][0]["nombre"] == "Colegio Ejemplo"
        pdf_bytes = pdf_path.read_bytes()
        assert pdf_bytes.startswith(b"%PDF-")
        assert b"/Subtype /Link" not in pdf_bytes
        assert pdf_bytes.count(b"/Type /Page") >= 2
        media_boxes = re.findall(rb"/MediaBox\s*\[([^\]]+)\]", pdf_bytes)
        assert media_boxes
        assert all(
            float(width) > float(height)
            for left, bottom, width, height in [
                map(float, media_box.split()) for media_box in media_boxes
            ]
        )
    finally:
        runner.shutdown()


def test_export_runner_includes_clickable_maps_links_in_excel_and_pdf(tmp_path, qtbot):
    database_path = tmp_path / "schools.sqlite3"
    _create_database(database_path, record_count=2)
    with closing(sqlite3.connect(database_path)) as database, database:
        payload = json.loads(
            database.execute("SELECT payload FROM records LIMIT 1").fetchone()[0]
        )
        payload.update(nivel="secundaria", latitud=None)
        database.execute(
            "UPDATE records SET payload = ? WHERE rowid = 2", (json.dumps(payload),)
        )

    excel_path = tmp_path / "maps.xlsx"
    pdf_path = tmp_path / "maps.pdf"
    runner = ExportRunner(ExportData(FilesystemExportGateway()))
    try:
        for kind, path in (("excel", excel_path), ("pdf", pdf_path)):
            assert _run_export(qtbot, runner, kind, database_path, path, True) == (
                "completed",
                kind,
                str(path),
            )

        workbook = load_workbook(excel_path)
        try:
            sheet = workbook.active
            assert sheet is not None
            assert len(sheet.tables) == 2
            for table in sheet.tables.values():
                assert table.ref.split(":")[1].startswith("I")
                assert table.tableColumns[-1].name == "Google Maps"
            cells = [
                sheet.cell(row=row, column=9) for row in range(1, sheet.max_row + 1)
            ]
            assert sum(cell.value == "Google Maps" for cell in cells) == 2
            links = [cell.hyperlink.target for cell in cells if cell.hyperlink]
            assert links == [
                "https://www.google.com/maps/search/?api=1&query=-12.1,-77.2"
            ]
            assert sum(cell.value == "Ver mapa" for cell in cells) == 1
        finally:
            workbook.close()
        pdf = pdf_path.read_bytes()
        assert b"/Subtype /Link" in pdf
        assert b"https://www.google.com/maps/search/?api=1&query=-12.1,-77.2" in pdf
        assert pdf.count(b"/Subtype /Link") == 1
    finally:
        runner.shutdown()


def test_pdf_maps_links_survive_page_breaks(tmp_path, qtbot):
    database_path = tmp_path / "schools.sqlite3"
    output_path = tmp_path / "maps.pdf"
    _create_database(database_path, record_count=60)
    runner = ExportRunner(ExportData(FilesystemExportGateway()))
    try:
        assert _run_export(qtbot, runner, "pdf", database_path, output_path, True) == (
            "completed",
            "pdf",
            str(output_path),
        )
        pdf = output_path.read_bytes()
        assert pdf.count(b"/Type /Page") >= 3
        assert pdf.count(b"/Subtype /Link") == 60
    finally:
        runner.shutdown()
