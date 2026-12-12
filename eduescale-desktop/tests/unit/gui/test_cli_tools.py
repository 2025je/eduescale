import json
import logging
from pathlib import Path

import pytest
from openpyxl import load_workbook
from PySide6.QtCore import QSettings
from sqlalchemy import insert

from eduescale.gui import cli_tools
from eduescale.gui.cli_tools import RuntimeOptions
from eduescale.infrastructure.exports.excel import EXCEL_FIELDS
from eduescale.infrastructure.persistence import offline_database
from eduescale.infrastructure.runtime import paths


@pytest.fixture(autouse=True)
def isolated_runtime():
    logger = logging.getLogger("eduescale")
    handlers = tuple(logger.handlers)
    level = logger.level
    directories = (paths._data_directory, paths._cache_directory)
    default_format = QSettings.defaultFormat()
    yield
    for handler in tuple(logger.handlers):
        if handler not in handlers:
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(level)
    paths._data_directory, paths._cache_directory = directories
    QSettings.setDefaultFormat(default_format)


def test_print_paths_reports_isolated_locations(tmp_path, capsys):
    options = RuntimeOptions(data_dir=tmp_path / "data")

    assert cli_tools.print_paths(options) == 0

    output = capsys.readouterr().out
    data = (tmp_path / "data").resolve()
    assert f"Datos: {data}" in output
    assert f"Caché: {data / 'cache'}" in output
    assert f"Archivo de registro: {data / 'logs' / 'eduescale.log'}" in output
    assert "Base offline: (no configurada)" in output


def test_log_file_overrides_log_directory_in_printed_paths(tmp_path, capsys):
    log_file = tmp_path / "custom" / "run.log"
    options = RuntimeOptions(data_dir=tmp_path / "data", log_file=log_file)

    cli_tools.print_paths(options)

    output = capsys.readouterr().out
    assert f"Registros: {log_file.parent}" in output
    assert f"Archivo de registro: {log_file}" in output


def test_open_logs_creates_and_opens_the_log_directory(tmp_path):
    opened = []
    options = RuntimeOptions(log_dir=tmp_path / "logs")

    assert cli_tools.open_logs(options, opened.append) == 0

    assert opened == [tmp_path / "logs"]
    assert (tmp_path / "logs").is_dir()


def test_open_logs_reports_launcher_failure(tmp_path, capsys):
    def fail(_path: Path) -> None:
        raise OSError("no opener")

    assert cli_tools.open_logs(RuntimeOptions(log_dir=tmp_path), fail) == 1
    assert "no opener" in capsys.readouterr().out


def test_check_reports_environment_and_warns_without_database(tmp_path, capsys):
    options = RuntimeOptions(
        data_dir=tmp_path / "data", console_log=False, color="never"
    )

    assert cli_tools.run_checks(options, logging.INFO) == 0

    output = capsys.readouterr().out
    assert "[OK] Directorio de datos" in output
    assert "[OK] Recursos Qt" in output
    assert "[OK] Recursos del sistema" in output
    assert "[OK] Catálogo de distritos" in output
    assert "[AVISO] Base offline: no configurada" in output


def test_check_reports_resource_errors(tmp_path, capsys, monkeypatch):
    def fail(_path):
        raise OSError("disk unavailable")

    monkeypatch.setattr(cli_tools, "read_resource_diagnostics", fail)
    options = RuntimeOptions(data_dir=tmp_path / "data", console_log=False)
    assert cli_tools.run_checks(options, logging.INFO) == 1
    assert "[ERROR] Recursos del sistema: disk unavailable" in capsys.readouterr().out


def test_check_fails_for_invalid_database(tmp_path, capsys):
    database = tmp_path / "broken.sqlite3"
    database.write_text("not sqlite", encoding="utf-8")
    options = RuntimeOptions(data_dir=tmp_path / "data", console_log=False)

    assert cli_tools.run_checks(options, logging.INFO, database) == 1

    assert "[ERROR] Base offline" in capsys.readouterr().out


def test_debug_qml_enables_qt_logging_rules_without_overriding_user_rules(
    monkeypatch,
):
    monkeypatch.delenv("QT_LOGGING_RULES", raising=False)
    cli_tools.apply_debug_qml(RuntimeOptions(debug_qml=True))
    assert cli_tools.QML_DEBUG_RULES == cli_tools.os.environ["QT_LOGGING_RULES"]

    monkeypatch.setenv("QT_LOGGING_RULES", "custom=true")
    cli_tools.apply_debug_qml(RuntimeOptions(debug_qml=True))
    assert cli_tools.os.environ["QT_LOGGING_RULES"] == "custom=true"


def _create_database(path: Path) -> None:
    engine = offline_database.create_database_engine(path)
    offline_database.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(
            insert(offline_database.database_metadata),
            [{"key": "schema_version", "value": "4"}],
        )
        for name, region, province, district in (
            ("Colegio Lima", "Lima", "Lima", "Lima"),
            ("Colegio Cusco", "Cusco", "Cusco", "Cusco"),
        ):
            item = {
                **dict.fromkeys(EXCEL_FIELDS, ""),
                "nombre": name,
                "gestion": "publica",
                "nivel": "primaria",
                "gestion_dependencia": "A1",
            }
            connection.execute(
                insert(offline_database.records).values(
                    region=region,
                    province=province,
                    district=district,
                    payload=json.dumps(item),
                    **offline_database.record_search_keys(
                        region, province, district, item
                    ),
                )
            )
    engine.dispose()


def _search_file(path: Path, **search: object) -> Path:
    path.write_text(
        json.dumps({"version": 2, "searches": [{"name": "Prueba", **search}]}),
        encoding="utf-8",
    )
    return path


def test_headless_search_exports_matching_schools(tmp_path, capsys):
    database = tmp_path / "schools.sqlite3"
    _create_database(database)
    searches = _search_file(
        tmp_path / "searches.json",
        district_code="150101",
        management=["publica"],
        levels=["primaria"],
    )
    output = tmp_path / "out" / "schools.xlsx"
    options = RuntimeOptions(data_dir=tmp_path / "data", console_log=False)

    code = cli_tools.run_headless_export(
        options, logging.INFO, searches, output, database
    )

    printed = capsys.readouterr().out
    assert code == 0, printed
    assert "1 de 2 registros exportados" in printed
    workbook = load_workbook(output)
    values = [cell.value for row in workbook.active.iter_rows() for cell in row]
    assert "Colegio Lima" in values
    assert "Colegio Cusco" not in values


def test_headless_search_rejects_unknown_export_extension(tmp_path, capsys):
    options = RuntimeOptions(data_dir=tmp_path / "data", console_log=False)

    code = cli_tools.run_headless_export(
        options, logging.INFO, tmp_path / "s.json", tmp_path / "out.csv"
    )

    assert code == 2
    assert ".xlsx, .pdf o .eduescale" in capsys.readouterr().out


def test_headless_search_reports_invalid_search_file(tmp_path, capsys):
    database = tmp_path / "schools.sqlite3"
    _create_database(database)
    searches = tmp_path / "searches.json"
    searches.write_text("{}", encoding="utf-8")
    options = RuntimeOptions(data_dir=tmp_path / "data", console_log=False)

    code = cli_tools.run_headless_export(
        options, logging.INFO, searches, tmp_path / "out.xlsx", database
    )

    assert code == 1
    assert "Error:" in capsys.readouterr().out
    assert not (tmp_path / "out.xlsx").exists()
