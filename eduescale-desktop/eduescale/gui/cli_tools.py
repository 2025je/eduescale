"""Console-only commands and runtime options for the desktop application."""

import logging
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import psutil
from PySide6.QtCore import QCoreApplication, QSettings, QUrl

from eduescale.application.ports import ExportType
from eduescale.gui.adapters.standard_paths import (
    prepare_standard_paths,
    standard_directories,
)
from eduescale.gui.services.resource_diagnostics import (
    format_bytes,
    read_resource_diagnostics,
)
from eduescale.infrastructure.runtime.logging_config import (
    LOG_FILE_NAME,
    ColorMode,
    ConsoleFormat,
    configure_logging,
    console_output_stream,
)
from eduescale.infrastructure.runtime.paths import set_application_directories
from eduescale.infrastructure.runtime.type_guard import typechecked

LOGGER = logging.getLogger(__name__)
EXPORT_TYPES: dict[str, ExportType] = {
    ".xlsx": "excel",
    ".pdf": "pdf",
    ".eduescale": "eduescale",
}
QML_DEBUG_RULES = "qt.qml.*=true;qt.quick.*=true"


@dataclass(frozen=True)
class RuntimeOptions:
    data_dir: Path | None = None
    log_dir: Path | None = None
    log_file: Path | None = None
    log_format: ConsoleFormat = "text"
    console_log: bool = True
    color: ColorMode = "auto"
    debug_qml: bool = False


@dataclass(frozen=True)
class RuntimeEnvironment:
    data: Path
    cache: Path
    log_path: Path


def set_application_identity() -> None:
    QCoreApplication.setOrganizationName("2025je")
    QCoreApplication.setApplicationName("EduEscale")


@typechecked
def apply_debug_qml(options: RuntimeOptions) -> None:
    if options.debug_qml:
        os.environ.setdefault("QT_LOGGING_RULES", QML_DEBUG_RULES)


@typechecked
def use_data_directory(data_dir: Path) -> tuple[Path, Path]:
    data = data_dir.resolve()
    cache = data / "cache"
    settings = data / "settings"
    for directory in (data, cache, settings):
        directory.mkdir(parents=True, exist_ok=True)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(settings)
    )
    return data, cache


@typechecked
def log_path_for(options: RuntimeOptions, data: Path) -> Path:
    if options.log_file is not None:
        return options.log_file
    return (options.log_dir or data / "logs") / LOG_FILE_NAME


@typechecked
def logging_options(options: RuntimeOptions, level: int) -> dict[str, Any]:
    return {
        "directory": options.log_dir,
        "level": level,
        "log_file": options.log_file,
        "console": options.console_log,
        "console_format": options.log_format,
        "color": options.color,
    }


@typechecked
def configure_runtime_logging(options: RuntimeOptions, level: int) -> Path:
    return configure_logging(**logging_options(options, level))


@typechecked
def prepare_environment(
    options: RuntimeOptions, level: int, *, migrate: bool
) -> RuntimeEnvironment:
    set_application_identity()
    if options.data_dir is not None:
        data, cache = use_data_directory(options.data_dir)
    elif migrate:
        data, cache = prepare_standard_paths(QSettings())
    else:
        data, cache = standard_directories()
    set_application_directories(data, cache)
    return RuntimeEnvironment(data, cache, configure_runtime_logging(options, level))


def _write(lines: list[str]) -> None:
    stream = console_output_stream()
    if stream is None:
        return
    stream.write("\n".join(lines) + "\n")
    stream.flush()


def _settings_file() -> str:
    return QSettings().fileName()


def _offline_database(override: Path | None) -> Path | None:
    if override is not None:
        return override
    from eduescale.gui.services.preferences import QSettingsDesktopPreferences

    return QSettingsDesktopPreferences(QSettings()).offline_database_path()


@typechecked
def print_paths(options: RuntimeOptions) -> int:
    set_application_identity()
    if options.data_dir is not None:
        data = options.data_dir.resolve()
        cache = data / "cache"
        settings_file = str(data / "settings" / "2025je" / "EduEscale.ini")
        database = None
    else:
        data, cache = standard_directories()
        settings_file = _settings_file()
        database = _offline_database(None)
    log_path = log_path_for(options, data)
    _write(
        [
            f"Datos: {data}",
            f"Caché: {cache}",
            f"Registros: {log_path.parent}",
            f"Archivo de registro: {log_path}",
            f"Configuración: {settings_file}",
            f"Base offline: {database if database is not None else '(no configurada)'}",
        ]
    )
    return 0


def _is_writable(directory: Path) -> bool:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=directory):
            pass
    except OSError:
        return False
    return True


@typechecked
def run_checks(
    options: RuntimeOptions, level: int, database: Path | None = None
) -> int:
    results: list[tuple[str, str, str]] = []

    def record(name: str, status: str, detail: str) -> None:
        results.append((name, status, detail))

    try:
        environment = prepare_environment(options, level, migrate=False)
    except OSError as error:
        _write([f"[ERROR] Directorios: {error}"])
        return 1
    for name, directory in (
        ("Directorio de datos", environment.data),
        ("Directorio de caché", environment.cache),
        ("Directorio de registros", environment.log_path.parent),
    ):
        record(
            name,
            "OK" if _is_writable(directory) else "ERROR",
            str(directory),
        )
    try:
        resources = read_resource_diagnostics(environment.data)
        record(
            "Recursos del sistema",
            "OK",
            f"proceso {format_bytes(resources.process_memory_bytes)}; "
            f"memoria {format_bytes(resources.system_memory_used_bytes)} / "
            f"{format_bytes(resources.system_memory_total_bytes)}; "
            f"disco libre {format_bytes(resources.disk_free_bytes)} / "
            f"{format_bytes(resources.disk_total_bytes)}",
        )
    except (OSError, psutil.Error) as error:
        LOGGER.exception("Could not read resource diagnostics.")
        record("Recursos del sistema", "ERROR", str(error))
    try:
        from eduescale.gui.adapters.resources import read_resource_bytes
        from eduescale.gui.services.district_map_catalog import DistrictMapCatalog

        read_resource_bytes("qml/Main.qml")
        record("Recursos Qt", "OK", "qml/Main.qml")
        districts = len(DistrictMapCatalog().district_metadata)
        record(
            "Catálogo de distritos",
            "OK" if districts else "ERROR",
            f"{districts} distritos",
        )
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        record("Recursos Qt", "ERROR", str(error))
    for module, name in (
        ("PySide6.QtWebEngineQuick", "Qt WebEngine"),
        ("PySide6.QtQuickControls2", "Qt Quick Controls"),
    ):
        found = find_spec(module) is not None
        record(name, "OK" if found else "ERROR", module)
    record(
        "Valhalla (rutas)",
        "OK" if find_spec("valhalla") is not None else "AVISO",
        "disponible" if find_spec("valhalla") else "no instalado; sin rutas locales",
    )
    selected = _offline_database(database)
    if selected is None:
        record("Base offline", "AVISO", "no configurada")
    else:
        try:
            from eduescale.application.use_cases.offline_database import (
                OfflineDatabaseUseCases,
            )
            from eduescale.infrastructure.persistence.deferred_local_database import (
                DeferredOfflineDatabaseRepository,
            )

            OfflineDatabaseUseCases(DeferredOfflineDatabaseRepository()).validate(
                selected
            )
            record("Base offline", "OK", str(selected))
        except Exception as error:  # noqa: BLE001 - report every validation failure
            record("Base offline", "ERROR", f"{selected}: {error}")
    _write([f"[{status}] {name}: {detail}" for name, status, detail in results])
    return 1 if any(status == "ERROR" for _, status, _ in results) else 0


def _open_path(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(
            ["open" if sys.platform == "darwin" else "xdg-open", str(path)]
        )


@typechecked
def open_logs(
    options: RuntimeOptions,
    opener: Callable[[Path], None] = _open_path,
) -> int:
    set_application_identity()
    data = (
        options.data_dir.resolve()
        if options.data_dir is not None
        else standard_directories()[0]
    )
    directory = log_path_for(options, data).parent
    try:
        directory.mkdir(parents=True, exist_ok=True)
        opener(directory)
    except OSError as error:
        _write([f"No se pudo abrir {directory}: {error}"])
        return 1
    return 0


@typechecked
def run_headless_export(
    options: RuntimeOptions,
    level: int,
    search_file: Path,
    export_path: Path,
    database: Path | None = None,
) -> int:
    export_type = EXPORT_TYPES.get(export_path.suffix.lower())
    if export_type is None:
        _write(["La exportación debe terminar en .xlsx, .pdf o .eduescale."])
        return 2
    try:
        prepare_environment(options, level, migrate=options.data_dir is None)
        selected = _offline_database(database)
        if selected is None:
            _write(["Indica una base offline con --database o configúrala en la app."])
            return 1
        return _search_and_export(search_file, export_path, export_type, selected)
    except Exception as error:
        LOGGER.exception("Headless search failed.")
        _write([f"Error: {getattr(error, 'details', error)}"])
        return 1


@typechecked
def _search_and_export(
    search_file: Path, export_path: Path, export_type: ExportType, database: Path
) -> int:
    from eduescale.application.use_cases.export_data import ExportData
    from eduescale.application.use_cases.offline_database import (
        OfflineDatabaseUseCases,
    )
    from eduescale.gui.services.district_map_catalog import DistrictMapCatalog
    from eduescale.gui.services.saved_search_service import (
        PortableSavedSearchService,
    )
    from eduescale.gui.services.school_search_service import (
        SchoolSearchRequestService,
    )
    from eduescale.infrastructure.exports.gateway import FilesystemExportGateway
    from eduescale.infrastructure.persistence.deferred_local_database import (
        DeferredOfflineDatabaseRepository,
    )

    catalog = DistrictMapCatalog()
    searches = PortableSavedSearchService(catalog).load(
        QUrl.fromLocalFile(str(search_file)).toString()
    )
    filter_sets: list[dict[str, object]] = [
        {
            "region_code": search["regionCode"],
            "province_code": search["provinceCode"],
            "district_code": search["districtCode"],
            "management": search["management"],
            "level": search["level"],
        }
        for search in searches
    ]
    use_cases = OfflineDatabaseUseCases(DeferredOfflineDatabaseRepository())
    request = SchoolSearchRequestService(catalog, use_cases).prepare(
        QUrl.fromLocalFile(str(export_path)).toString(),
        filter_sets,
        "offline",
        database,
    )
    if request.local_filters is None:
        raise ValueError("No se pudieron preparar los filtros locales.")
    with tempfile.TemporaryDirectory(prefix="eduescale-cli-") as directory:
        results = Path(directory) / "results.sqlite3"
        total, matched = use_cases.search(
            database,
            results,
            request.local_filters,
            lambda: False,
            lambda processed, total, matched: LOGGER.debug(
                "Searched %d of %d records; %d match.", processed, total, matched
            ),
        )
        export_path.parent.mkdir(parents=True, exist_ok=True)
        ExportData(FilesystemExportGateway()).execute(export_type, results, export_path)
    LOGGER.info("Exported %d of %d schools to %s.", matched, total, export_path)
    _write([f"{matched} de {total} registros exportados a {export_path}"])
    return 0
