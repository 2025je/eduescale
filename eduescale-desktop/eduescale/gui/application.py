import ctypes
import json
import logging
import sqlite3
import sys
from collections.abc import Callable
from enum import Enum
from pathlib import Path
from typing import Annotated

import typer
from dependency_injector import containers, providers
from PySide6.QtCore import (
    QMetaObject,
    QRect,
    QSettings,
    qInstallMessageHandler,
    qSetMessagePattern,
)
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWebEngineQuick import QtWebEngineQuick
from PySide6.QtWidgets import QApplication, QMessageBox

from eduescale.application.export_policy import eduescale_application_version
from eduescale.application.exports.export_eduescale import ExportEduEscale
from eduescale.application.exports.export_excel import ExportExcel
from eduescale.application.exports.export_pdf import ExportPdf
from eduescale.application.offline.inspect_database import InspectDatabase
from eduescale.application.offline.search_offline import SearchOffline
from eduescale.application.offline.update_database import UpdateDatabase
from eduescale.application.schools.get_school_details import GetSchoolDetails
from eduescale.application.schools.list_schools import ListSchools
from eduescale.application.use_cases.export_data import ExportData
from eduescale.application.use_cases.offline_database import (
    OfflineDatabaseUseCases,
)
from eduescale.gui.adapters.basemap import BasemapManager
from eduescale.gui.adapters.basemap_scheme import register_basemap_scheme
from eduescale.gui.adapters.download_runner import DownloadRunner
from eduescale.gui.adapters.export_runner import ExportRunner
from eduescale.gui.adapters.local_database import LocalDatabaseSearchRunner
from eduescale.gui.adapters.location_provider import ESCALELocationProvider
from eduescale.gui.adapters.location_service import LocationService
from eduescale.gui.adapters.offline_map import OfflineMapRunner
from eduescale.gui.adapters.qt_logging import (
    QT_MESSAGE_PATTERN,
    log_qt_message,
)
from eduescale.gui.adapters.resources import resource_path, resource_url
from eduescale.gui.adapters.standard_paths import prepare_standard_paths
from eduescale.gui.adapters.system_tray import create_system_tray
from eduescale.gui.adapters.travel_time import TravelTimes
from eduescale.gui.cli_tools import (
    RuntimeOptions,
    apply_debug_qml,
    logging_options,
    open_logs,
    print_paths,
    run_checks,
    run_headless_export,
    use_data_directory,
)
from eduescale.gui.contracts.ports import (
    DistrictMapCatalogPort,
    DownloadRunnerPort,
    ExportRunnerPort,
    LocalDatabaseSearchRunnerPort,
    LocationServicePort,
    OfflineDatabaseUseCasesPort,
    OfflineMapRunnerPort,
)
from eduescale.gui.services.district_map_catalog import DistrictMapCatalog
from eduescale.gui.services.export_history import (
    ExportHistoryStorePort,
    QSettingsExportHistoryStore,
)
from eduescale.gui.services.export_request_service import (
    ExportRequestService,
    ExportRequestServicePort,
)
from eduescale.gui.services.offline_database_update import (
    OfflineDatabaseUpdateService,
    OfflineDatabaseUpdateServicePort,
)
from eduescale.gui.services.preferences import (
    DesktopPreferencesPort,
    QSettingsDesktopPreferences,
)
from eduescale.gui.services.saved_search_service import (
    PortableSavedSearchService,
    PortableSavedSearchServicePort,
)
from eduescale.gui.services.school_search_service import (
    SchoolSearchRequestService,
    SchoolSearchRequestServicePort,
)
from eduescale.gui.services.school_search_workflow import (
    SchoolSearchWorkflow,
    SchoolSearchWorkflowPort,
)
from eduescale.gui.services.task_timings import TaskTimer
from eduescale.gui.viewmodels import SchoolFinderViewModel
from eduescale.infrastructure.exports.gateway import FilesystemExportGateway
from eduescale.infrastructure.persistence.checkpoints import (
    DownloadCheckpointGateway,
)
from eduescale.infrastructure.persistence.deferred_local_database import (
    DeferredOfflineDatabaseRepository,
)
from eduescale.infrastructure.runtime.logging_config import configure_logging
from eduescale.infrastructure.runtime.paths import (
    application_cache_directory,
    application_data_directory,
    set_application_directories,
)

LOGGER = logging.getLogger(__name__)


def configure_source_app_id() -> None:
    if sys.platform != "win32" or getattr(sys, "frozen", False):
        return
    set_app_id = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
    set_app_id.argtypes = [ctypes.c_wchar_p]
    set_app_id.restype = ctypes.c_long
    result = set_app_id("EduEscale.Desktop.Source")
    if result:
        raise OSError(
            f"Could not set Windows AppUserModelID (HRESULT 0x{result & 0xFFFFFFFF:08X})"
        )


class ApplicationContainer(containers.DeclarativeContainer):
    offline_mode = providers.Object(False)
    initial_theme: providers.Object[str | None] = providers.Object(None)
    log_path: providers.Object[Path | None] = providers.Object(None)
    settings = providers.Singleton(QSettings)
    location_gateway = providers.Singleton(ESCALELocationProvider)
    location_service = providers.Factory(
        LocationService,
        provider=location_gateway,
    )
    checkpoint_gateway = providers.Singleton(DownloadCheckpointGateway)
    download_runner = providers.Singleton(
        DownloadRunner,
        checkpoint_gateway=checkpoint_gateway,
    )
    export_gateway = providers.Singleton(FilesystemExportGateway)
    export_excel = providers.Singleton(ExportExcel, gateway=export_gateway)
    export_pdf = providers.Singleton(ExportPdf, gateway=export_gateway)
    export_eduescale = providers.Singleton(ExportEduEscale, gateway=export_gateway)
    export_data = providers.Singleton(
        ExportData,
        gateway=export_gateway,
        excel=export_excel,
        pdf=export_pdf,
        eduescale=export_eduescale,
    )
    export_runner = providers.Factory(
        ExportRunner,
        use_case=export_data,
    )
    offline_database_repository = providers.Singleton(DeferredOfflineDatabaseRepository)
    inspect_database = providers.Singleton(
        InspectDatabase, repository=offline_database_repository
    )
    search_offline = providers.Singleton(
        SearchOffline, repository=offline_database_repository
    )
    update_database = providers.Singleton(
        UpdateDatabase, repository=offline_database_repository
    )
    list_schools = providers.Factory(ListSchools)
    get_school_details = providers.Factory(GetSchoolDetails)
    offline_database_use_cases = providers.Singleton(
        OfflineDatabaseUseCases,
        repository=offline_database_repository,
        inspect=inspect_database,
        search=search_offline,
        update=update_database,
    )
    local_database_search_runner = providers.Factory(
        LocalDatabaseSearchRunner,
        use_cases=offline_database_use_cases,
    )
    offline_map_runner = providers.Factory(
        OfflineMapRunner,
        use_cases=offline_database_use_cases,
    )
    school_search_workflow = providers.Factory(
        SchoolSearchWorkflow,
        download_runner=download_runner,
        local_database_search_runner=local_database_search_runner,
    )
    data_directory = providers.Callable(application_data_directory)
    cache_directory = providers.Callable(application_cache_directory)
    travel_times = providers.Factory(
        TravelTimes, data_directory=cache_directory, offline=offline_mode
    )
    basemap = providers.Factory(
        BasemapManager, data_directory=cache_directory, offline=offline_mode
    )
    export_history_store = providers.Factory(
        QSettingsExportHistoryStore,
        settings=settings,
    )
    preferences = providers.Factory(
        QSettingsDesktopPreferences,
        settings=settings,
    )
    district_map_catalog = providers.Singleton(DistrictMapCatalog)
    saved_search_service = providers.Factory(
        PortableSavedSearchService,
        district_map_catalog=district_map_catalog,
    )
    school_search_service = providers.Factory(
        SchoolSearchRequestService,
        district_map_catalog=district_map_catalog,
        offline_database_use_cases=offline_database_use_cases,
    )
    offline_database_update_service = providers.Factory(
        OfflineDatabaseUpdateService,
        offline_database_use_cases=offline_database_use_cases,
        offline_database_download=download_runner,
    )
    export_request_service = providers.Factory(ExportRequestService)
    school_finder_view_model = providers.Factory(
        SchoolFinderViewModel,
        location_service=location_service,
        school_search_workflow=school_search_workflow,
        preferences=preferences,
        export_runner=export_runner,
        offline_database_use_cases=offline_database_use_cases,
        offline_map_runner=offline_map_runner,
        offline_database_update_service=offline_database_update_service,
        export_history_store=export_history_store,
        district_map_catalog=district_map_catalog,
        saved_search_service=saved_search_service,
        school_search_service=school_search_service,
        export_request_service=export_request_service,
        data_directory=data_directory,
        travel_times=travel_times,
        basemap=basemap,
        offline_mode=offline_mode,
        initial_theme=initial_theme,
        log_path=log_path,
    )


def configure_application_font(application: QGuiApplication) -> bool:
    font_path = resource_path("fonts/Roboto-Variable.ttf")
    font_id = QFontDatabase.addApplicationFont(font_path)
    if font_id < 0:
        LOGGER.error("Could not load Roboto font from %s", font_path)
        return False

    font_families = QFontDatabase.applicationFontFamilies(font_id)
    if "Roboto" not in font_families:
        LOGGER.error(
            "Roboto font file registered unexpected families: %s",
            font_families,
        )
        return False

    application.setFont(QFont("Roboto"))
    LOGGER.info("Using Roboto font from %s", font_path)
    return True


def configure_material_symbols_font() -> bool:
    symbols_path = resource_path("fonts/MaterialSymbolsOutlined.ttf")
    font_id = QFontDatabase.addApplicationFont(symbols_path)
    if font_id < 0:
        LOGGER.error(
            "Could not load Material Symbols font from %s",
            symbols_path,
        )
        return False

    font_families = QFontDatabase.applicationFontFamilies(font_id)
    if "Material Symbols Outlined" not in font_families:
        LOGGER.error(
            "Material Symbols font file registered unexpected families: %s",
            font_families,
        )
        return False

    LOGGER.info("Using Material Symbols font from %s", symbols_path)
    return True


def configure_application_icon(application: QGuiApplication) -> bool:
    icon_path = resource_path("assets/edutrack-logo.png")
    icon = QIcon(icon_path)
    if icon.isNull():
        LOGGER.error("Could not load application icon from %s", icon_path)
        return False

    application.setWindowIcon(icon)
    LOGGER.info("Using application icon from %s", icon_path)
    return True


def restore_window_position(
    window: QQuickWindow, application: QGuiApplication, state: dict[str, object]
) -> None:
    x, y = state.get("x"), state.get("y")
    if type(x) is not int or type(y) is not int:
        return
    restored_rect = QRect(x, y, window.width(), window.height())
    if any(
        restored_rect.intersected(screen.availableGeometry()).width() >= 100
        and restored_rect.intersected(screen.availableGeometry()).height() >= 100
        for screen in application.screens()
    ):
        window.setPosition(x, y)
    else:
        LOGGER.warning("Saved window position is outside the available screens.")


def create_view_model(
    location_service: LocationServicePort | None = None,
    download_runner: DownloadRunnerPort | None = None,
    export_runner: ExportRunnerPort | None = None,
    local_database_search_runner: LocalDatabaseSearchRunnerPort | None = None,
    offline_database_use_cases: OfflineDatabaseUseCasesPort | None = None,
    offline_database_update_service: OfflineDatabaseUpdateServicePort | None = None,
    export_history_store: ExportHistoryStorePort | None = None,
    district_map_catalog: DistrictMapCatalogPort | None = None,
    preferences: DesktopPreferencesPort | None = None,
    saved_search_service: PortableSavedSearchServicePort | None = None,
    school_search_service: SchoolSearchRequestServicePort | None = None,
    export_request_service: ExportRequestServicePort | None = None,
    school_search_workflow: SchoolSearchWorkflowPort | None = None,
    offline_map_runner: OfflineMapRunnerPort | None = None,
    *,
    offline_mode: bool = False,
    initial_theme: str | None = None,
    log_path: Path | None = None,
) -> SchoolFinderViewModel:
    container = ApplicationContainer()
    container.offline_mode.override(providers.Object(offline_mode))
    container.initial_theme.override(providers.Object(initial_theme))
    container.log_path.override(providers.Object(log_path))
    if location_service is not None:
        container.location_service.override(providers.Object(location_service))
    if download_runner is not None:
        container.download_runner.override(providers.Object(download_runner))
    if export_runner is not None:
        container.export_runner.override(providers.Object(export_runner))
    if local_database_search_runner is not None:
        container.local_database_search_runner.override(
            providers.Object(local_database_search_runner)
        )
    if offline_database_use_cases is not None:
        container.offline_database_use_cases.override(
            providers.Object(offline_database_use_cases)
        )
    if offline_map_runner is not None:
        container.offline_map_runner.override(providers.Object(offline_map_runner))
    if offline_database_update_service is not None:
        container.offline_database_update_service.override(
            providers.Object(offline_database_update_service)
        )
    if export_history_store is not None:
        container.export_history_store.override(providers.Object(export_history_store))
    if district_map_catalog is not None:
        container.district_map_catalog.override(providers.Object(district_map_catalog))
    if preferences is not None:
        container.preferences.override(providers.Object(preferences))
    if saved_search_service is not None:
        container.saved_search_service.override(providers.Object(saved_search_service))
    if school_search_service is not None:
        container.school_search_service.override(
            providers.Object(school_search_service)
        )
    if export_request_service is not None:
        container.export_request_service.override(
            providers.Object(export_request_service)
        )
    if school_search_workflow is not None:
        container.school_search_workflow.override(
            providers.Object(school_search_workflow)
        )
    return container.school_finder_view_model()


def main(
    view_model_factory: Callable[[], SchoolFinderViewModel] | None = None,
    *,
    tray_enabled: bool = False,
    qt_arguments: list[str] | None = None,
    log_level: int = logging.INFO,
    start_minimized: bool = False,
    restore_window: bool = True,
    theme: str | None = None,
    offline: bool = False,
    runtime: RuntimeOptions | None = None,
) -> int:
    runtime = runtime or RuntimeOptions()
    apply_debug_qml(runtime)
    startup_timer = TaskTimer("Iniciar interfaz")
    qSetMessagePattern(QT_MESSAGE_PATTERN)
    previous_qt_handler = qInstallMessageHandler(log_qt_message)
    try:
        configure_source_app_id()
        register_basemap_scheme()
        QtWebEngineQuick.initialize()
        QQuickStyle.setStyle("Universal")
        application = QApplication(sys.argv if qt_arguments is None else qt_arguments)
        application.setOrganizationName("2025je")
        application.setApplicationName("EduEscale")
        application.setApplicationDisplayName("Buscador de colegios - ESCALE")
        try:
            if runtime.data_dir is not None:
                data_directory, cache_directory = use_data_directory(runtime.data_dir)
            else:
                data_directory, cache_directory = prepare_standard_paths(QSettings())
        except (OSError, sqlite3.Error) as error:
            startup_timer.finish("Fallida")
            LOGGER.exception("Could not migrate application data.")
            QMessageBox.critical(
                None,
                "No se pudieron migrar los datos",
                f"{error}\n\nLos archivos originales se han conservado.",
            )
            return 1
        set_application_directories(data_directory, cache_directory)
        log_path = configure_logging(**logging_options(runtime, log_level))
        LOGGER.info("Starting EduEscale; log file: %s", log_path)
        if not configure_application_font(application):
            startup_timer.finish("Fallida")
            return 1
        if not configure_material_symbols_font():
            startup_timer.finish("Fallida")
            return 1
        if not configure_application_icon(application):
            startup_timer.finish("Fallida")
            return 1
        engine = QQmlApplicationEngine()
        engine.addImportPath(resource_url("qml").toString())
        view_model = (
            view_model_factory()
            if view_model_factory is not None
            else create_view_model(
                offline_mode=offline, initial_theme=theme, log_path=log_path
            )
        )
        tray = create_system_tray(application, view_model) if tray_enabled else None
        engine.setInitialProperties(
            {"viewModel": view_model, "trayController": tray, "visible": False}
        )
        qml_url = resource_url("qml/Main.qml")
        engine.load(qml_url)
        if not engine.rootObjects():
            startup_timer.finish("Fallida")
            LOGGER.error(
                "Could not load the main QML interface from %s", qml_url.toString()
            )
            view_model.shutdown()
            return 1
        window = engine.rootObjects()[0]
        if not isinstance(window, QQuickWindow):
            raise TypeError("The main QML root must be a QQuickWindow.")

        def first_frame() -> None:
            startup_timer.finish("Completada")
            window.frameSwapped.disconnect(first_frame)

        window.frameSwapped.connect(first_frame)
        window.create()
        window.setIcon(application.windowIcon())
        if tray is not None:
            tray.set_window(window)
        window_state = (
            json.loads(view_model.loadUiState("window")) if restore_window else {}
        )
        if restore_window:
            restore_window_position(window, application, window_state)
        else:
            window.resize(1280, 760)
        if not window.setProperty(
            "windowNormalX", window.x()
        ) or not window.setProperty("windowNormalY", window.y()):
            raise RuntimeError("Could not initialize the normal window position.")
        if start_minimized and tray is not None and tray.hideToTray():
            window.frameSwapped.disconnect(first_frame)
            startup_timer.finish("Completada")
        elif start_minimized:
            window.showMinimized()
        elif window_state.get("maximized") is True:
            window.showMaximized()
        else:
            window.show()
        if not window.setProperty("windowStateReady", True):
            raise RuntimeError("Could not initialize window state persistence.")

        def save_ui_state_on_exit() -> None:
            if not QMetaObject.invokeMethod(window, "saveUiStateOnExit"):
                LOGGER.error("Could not save UI state before exiting.")

        application.aboutToQuit.connect(save_ui_state_on_exit)
        application.aboutToQuit.connect(view_model.shutdown)
        exit_code = application.exec()
        LOGGER.info("EduEscale exited with code %d.", exit_code)
        return exit_code
    except Exception:
        startup_timer.finish("Fallida")
        LOGGER.exception("EduEscale terminated unexpectedly.")
        raise
    finally:
        startup_timer.finish("Cancelada")
        qInstallMessageHandler(previous_qt_handler)


app = typer.Typer(
    add_completion=False,
    pretty_exceptions_enable=False,
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)


class LogLevel(str, Enum):
    debug = "DEBUG"
    info = "INFO"
    warning = "WARNING"
    error = "ERROR"
    critical = "CRITICAL"


class Theme(str, Enum):
    system = "system"
    light = "light"
    dark = "dark"


class LogFormat(str, Enum):
    text = "text"
    json = "json"


class ColorChoice(str, Enum):
    auto = "auto"
    always = "always"
    never = "never"


def _show_version(value: bool) -> None:
    if value:
        typer.echo(f"EduEscale {eduescale_application_version()}")
        raise typer.Exit()


@app.command()
def launch(
    ctx: typer.Context,
    tray: Annotated[
        bool,
        typer.Option("--tray", help="Activar el icono de la bandeja del sistema."),
    ] = False,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_show_version,
            is_eager=True,
            help="Mostrar la versión y salir.",
        ),
    ] = False,
    log_level: Annotated[
        LogLevel | None,
        typer.Option(
            "--log-level",
            case_sensitive=False,
            envvar="EDUESCALE_LOG_LEVEL",
            help="Nivel de los registros (por defecto, INFO).",
        ),
    ] = None,
    verbose: Annotated[
        bool,
        typer.Option("--verbose", help="Equivale a --log-level DEBUG."),
    ] = False,
    quiet: Annotated[
        int,
        typer.Option(
            "--quiet",
            count=True,
            help="Muestra solo advertencias; repetido, errores y fallos críticos.",
        ),
    ] = 0,
    log_format: Annotated[
        LogFormat,
        typer.Option(
            "--log-format",
            case_sensitive=False,
            envvar="EDUESCALE_LOG_FORMAT",
            help="Formato de los registros en consola.",
        ),
    ] = LogFormat.text,
    log_file: Annotated[
        Path | None,
        typer.Option(
            "--log-file",
            dir_okay=False,
            resolve_path=True,
            envvar="EDUESCALE_LOG_FILE",
            help="Archivo de registro de esta ejecución.",
        ),
    ] = None,
    log_dir: Annotated[
        Path | None,
        typer.Option(
            "--log-dir",
            file_okay=False,
            resolve_path=True,
            envvar="EDUESCALE_LOG_DIR",
            help="Carpeta de registros de esta ejecución.",
        ),
    ] = None,
    no_console_log: Annotated[
        bool,
        typer.Option("--no-console-log", help="Escribir registros solo en archivo."),
    ] = False,
    color: Annotated[
        ColorChoice,
        typer.Option(
            "--color",
            case_sensitive=False,
            envvar="EDUESCALE_COLOR",
            help="Color en la consola; auto respeta NO_COLOR.",
        ),
    ] = ColorChoice.auto,
    data_dir: Annotated[
        Path | None,
        typer.Option(
            "--data-dir",
            file_okay=False,
            resolve_path=True,
            envvar="EDUESCALE_DATA_DIR",
            help="Datos, caché y configuración aislados en esta carpeta.",
        ),
    ] = None,
    debug_qml: Annotated[
        bool,
        typer.Option(
            "--debug-qml/--no-debug-qml",
            envvar="EDUESCALE_DEBUG_QML",
            help="Registrar mensajes detallados de QML.",
        ),
    ] = False,
    print_paths_only: Annotated[
        bool,
        typer.Option("--print-paths", help="Mostrar las rutas usadas y salir."),
    ] = False,
    check: Annotated[
        bool,
        typer.Option("--check", help="Diagnosticar el entorno y salir."),
    ] = False,
    open_logs_only: Annotated[
        bool,
        typer.Option("--open-logs", help="Abrir la carpeta de registros y salir."),
    ] = False,
    search: Annotated[
        Path | None,
        typer.Option(
            "--search",
            exists=True,
            dir_okay=False,
            resolve_path=True,
            help="Búsquedas JSON portables para ejecutar sin interfaz.",
        ),
    ] = None,
    export: Annotated[
        Path | None,
        typer.Option(
            "--export",
            dir_okay=False,
            resolve_path=True,
            help="Destino .xlsx, .pdf o .eduescale de --search.",
        ),
    ] = None,
    database: Annotated[
        Path | None,
        typer.Option(
            "--database",
            exists=True,
            dir_okay=False,
            resolve_path=True,
            envvar="EDUESCALE_DATABASE",
            help="Base offline para --search o --check.",
        ),
    ] = None,
    start_minimized: Annotated[
        bool,
        typer.Option("--start-minimized", help="Iniciar minimizada o en la bandeja."),
    ] = False,
    theme: Annotated[
        Theme | None,
        typer.Option(
            "--theme",
            case_sensitive=False,
            envvar="EDUESCALE_THEME",
            help="Tema inicial de esta ejecución.",
        ),
    ] = None,
    no_restore_window: Annotated[
        bool,
        typer.Option(
            "--no-restore-window",
            help="No restaurar la posición ni el tamaño de la ventana.",
        ),
    ] = False,
    offline: Annotated[
        bool,
        typer.Option(
            "--offline/--no-offline",
            envvar="EDUESCALE_OFFLINE",
            help="Desactivar las funciones de red de la aplicación.",
        ),
    ] = False,
) -> None:
    if verbose and quiet:
        raise typer.BadParameter("--verbose y --quiet no se pueden combinar.")
    if log_file is not None and log_dir is not None:
        file_source = ctx.get_parameter_source("log_file")
        dir_source = ctx.get_parameter_source("log_dir")
        if (
            file_source is not None
            and file_source.name == "COMMANDLINE"
            and dir_source is not None
            and dir_source.name == "ENVIRONMENT"
        ):
            log_dir = None
        elif (
            dir_source is not None
            and dir_source.name == "COMMANDLINE"
            and file_source is not None
            and file_source.name == "ENVIRONMENT"
        ):
            log_file = None
        else:
            raise typer.BadParameter("--log-file y --log-dir no se pueden combinar.")
    if (search is None) != (export is None):
        raise typer.BadParameter("--search y --export deben usarse juntos.")
    modes = [print_paths_only, check, open_logs_only, search is not None]
    if sum(modes) > 1:
        raise typer.BadParameter(
            "--print-paths, --check, --open-logs y --search son excluyentes."
        )
    if log_level is not None:
        level_name = log_level.value
    elif quiet:
        level_name = ("WARNING", "ERROR", "CRITICAL")[min(quiet, 3) - 1]
    elif verbose or debug_qml:
        level_name = "DEBUG"
    else:
        level_name = "INFO"
    level = getattr(logging, level_name)
    runtime = RuntimeOptions(
        data_dir=data_dir,
        log_dir=log_dir,
        log_file=log_file,
        log_format=log_format.value,
        console_log=not no_console_log,
        color=color.value,
        debug_qml=debug_qml,
    )
    if print_paths_only:
        raise typer.Exit(code=print_paths(runtime))
    if open_logs_only:
        raise typer.Exit(code=open_logs(runtime))
    if check:
        raise typer.Exit(code=run_checks(runtime, level, database))
    if search is not None and export is not None:
        raise typer.Exit(
            code=run_headless_export(runtime, level, search, export, database)
        )
    raise typer.Exit(
        code=main(
            tray_enabled=tray,
            qt_arguments=[sys.argv[0], *ctx.args],
            log_level=level,
            start_minimized=start_minimized,
            restore_window=not no_restore_window,
            theme=theme.value if theme is not None else None,
            offline=offline,
            runtime=runtime,
        )
    )


def cli() -> None:
    app()


if __name__ == "__main__":
    cli()
