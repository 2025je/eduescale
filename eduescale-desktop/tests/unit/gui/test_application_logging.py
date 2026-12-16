import ctypes
import logging
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtQuick import QQuickWindow
from rich.text import Text
from typer.testing import CliRunner

from eduescale.gui import application as app_module
from eduescale.gui.cli_tools import RuntimeOptions


def test_gui_import_defers_excel_and_pdf():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; import eduescale.gui.application; "
                "assert 'openpyxl' not in sys.modules; "
                "assert 'eduescale.infrastructure.exports.excel' not in sys.modules; "
                "assert 'eduescale.infrastructure.exports.pdf' not in sys.modules; "
                "assert 'sqlalchemy' not in sys.modules; "
                "assert 'eduescale.infrastructure.persistence.snapshot_import' "
                "not in sys.modules"
            ),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_restore_window_position_rejects_disconnected_screen(qapp, caplog):
    window = QQuickWindow()
    window.resize(560, 600)
    screen = qapp.primaryScreen().availableGeometry()
    app_module.restore_window_position(
        window, qapp, {"x": screen.x() + 10, "y": screen.y() + 10}
    )
    assert (window.x(), window.y()) == (screen.x() + 10, screen.y() + 10)
    app_module.restore_window_position(window, qapp, {"x": 100000, "y": 100000})
    assert (window.x(), window.y()) == (screen.x() + 10, screen.y() + 10)
    assert "outside the available screens" in caplog.text


def test_source_app_id_is_configured_on_windows(mocker):
    set_app_id = mocker.Mock(return_value=0)
    mocker.patch.object(app_module.sys, "platform", "win32")
    mocker.patch.object(app_module.sys, "frozen", False, create=True)
    mocker.patch.object(
        ctypes,
        "windll",
        SimpleNamespace(
            shell32=SimpleNamespace(SetCurrentProcessExplicitAppUserModelID=set_app_id)
        ),
        create=True,
    )

    app_module.configure_source_app_id()

    set_app_id.assert_called_once_with("EduEscale.Desktop.Source")


@pytest.mark.parametrize("platform, frozen", [("linux", False), ("win32", True)])
def test_source_app_id_does_not_change_other_launches(mocker, platform, frozen):
    mocker.patch.object(app_module.sys, "platform", platform)
    mocker.patch.object(app_module.sys, "frozen", frozen, create=True)
    mocker.patch.object(ctypes, "windll", None, create=True)

    app_module.configure_source_app_id()


def test_source_app_id_reports_windows_failure(mocker):
    set_app_id = mocker.Mock(return_value=-2147467259)
    mocker.patch.object(app_module.sys, "platform", "win32")
    mocker.patch.object(app_module.sys, "frozen", False, create=True)
    mocker.patch.object(
        ctypes,
        "windll",
        SimpleNamespace(
            shell32=SimpleNamespace(SetCurrentProcessExplicitAppUserModelID=set_app_id)
        ),
        create=True,
    )

    with pytest.raises(OSError, match="HRESULT 0x80004005"):
        app_module.configure_source_app_id()


@pytest.mark.parametrize(
    "window_loaded, tray_requested, tray_available, maximized, start_minimized, restore_window, expected_exit",
    [
        (True, False, True, False, False, True, 0),
        (True, True, False, False, False, True, 0),
        (True, True, True, True, False, True, 0),
        (False, False, False, False, False, True, 1),
        (True, False, False, True, True, True, 0),
        (True, True, False, True, True, True, 0),
        (True, True, True, True, True, True, 0),
        (True, False, False, True, False, False, 0),
    ],
)
def test_application_logs_startup_and_exit_or_load_failure(
    mocker,
    caplog,
    window_loaded,
    tray_requested,
    tray_available,
    maximized,
    start_minimized,
    restore_window,
    expected_exit,
):
    calls = []
    exit_callbacks = []
    frame_callbacks = []
    icon = object()

    class FakeWindow:
        frameSwapped = SimpleNamespace(
            connect=frame_callbacks.append, disconnect=frame_callbacks.remove
        )

        def create(self):
            calls.append("create")

        def setIcon(self, value):
            assert value is icon
            calls.append("set_icon")

        def show(self):
            calls.append("show")

        def showMaximized(self):
            calls.append("show_maximized")

        def showMinimized(self):
            calls.append("show_minimized")

        def resize(self, width, height):
            calls.append(("resize", width, height))

        def x(self):
            return 10

        def y(self):
            return 20

        def setProperty(self, name, value):
            assert (name, value) in (
                ("windowStateReady", True),
                ("windowNormalX", 10),
                ("windowNormalY", 20),
            )
            return True

        def saveUiStateOnExit(self):
            pass

    app = SimpleNamespace(
        setOrganizationName=lambda value: None,
        setApplicationName=lambda value: None,
        setApplicationDisplayName=lambda value: None,
        windowIcon=lambda: icon,
        aboutToQuit=SimpleNamespace(connect=exit_callbacks.append),
        exec=lambda: (
            [callback() for callback in frame_callbacks[:]],
            [callback() for callback in exit_callbacks],
            0,
        )[2],
    )
    initial_properties = []
    engine = SimpleNamespace(
        addImportPath=lambda path: None,
        setInitialProperties=initial_properties.append,
        load=lambda url: None,
        rootObjects=lambda: [FakeWindow()] if window_loaded else [],
    )
    view_model = SimpleNamespace(
        shutdown=lambda: calls.append("shutdown"),
        loadUiState=lambda _: '{"maximized":true}' if maximized else "{}",
    )
    tray = (
        SimpleNamespace(
            set_window=lambda window: calls.append("set_window"),
            hideToTray=lambda: calls.append("hide_to_tray") or True,
        )
        if tray_available
        else None
    )
    mocker.patch.object(
        app_module, "configure_logging", lambda **_: Path("eduescale.log")
    )
    mocker.patch.object(
        app_module, "configure_source_app_id", lambda: calls.append("set_app_id")
    )
    mocker.patch.object(app_module, "qInstallMessageHandler", lambda handler: None)
    mocker.patch.object(
        app_module, "QtWebEngineQuick", SimpleNamespace(initialize=lambda: None)
    )
    mocker.patch.object(
        app_module, "QQuickStyle", SimpleNamespace(setStyle=lambda _: None)
    )

    def create_application(_):
        calls.append("create_application")
        return app

    mocker.patch.object(app_module, "QApplication", create_application)
    create_tray = mocker.patch.object(
        app_module, "create_system_tray", return_value=tray
    )
    mocker.patch.object(app_module, "QSettings", lambda: None)
    mocker.patch.object(
        app_module,
        "prepare_standard_paths",
        lambda _: (Path("data"), Path("cache")),
    )
    mocker.patch.object(app_module, "set_application_directories", lambda *_: None)
    mocker.patch.object(app_module, "configure_application_font", lambda _: True)
    mocker.patch.object(app_module, "configure_material_symbols_font", lambda: True)
    mocker.patch.object(app_module, "configure_application_icon", lambda _: True)
    mocker.patch.object(app_module, "QQmlApplicationEngine", lambda: engine)
    mocker.patch.object(app_module, "QQuickWindow", FakeWindow)
    mocker.patch.object(
        app_module.QMetaObject,
        "invokeMethod",
        lambda window, name: calls.append("flush") or True,
    )

    with caplog.at_level(logging.INFO, logger="eduescale"):
        assert (
            app_module.main(
                lambda: view_model,
                tray_enabled=tray_requested,
                start_minimized=start_minimized,
                restore_window=restore_window,
            )
            == expected_exit
        )

    assert "Starting EduEscale" in caplog.text
    startup = [
        record
        for record in caplog.records
        if record.name == "eduescale.task_timings"
        and record.task_name == "Iniciar interfaz"
    ]
    assert len(startup) == 1
    assert startup[0].task_outcome == ("Completada" if window_loaded else "Fallida")
    assert not frame_callbacks
    assert initial_properties[0]["visible"] is False
    assert initial_properties[0]["trayController"] is (tray if tray_requested else None)
    assert create_tray.call_count == int(tray_requested)
    if window_loaded:
        assert "EduEscale exited with code 0" in caplog.text
        expected = ["set_app_id", "create_application", "create", "set_icon"]
        if tray_requested and tray_available:
            expected.append("set_window")
        if not restore_window:
            expected.append(("resize", 1280, 760))
        if start_minimized and tray_requested and tray_available:
            show = "hide_to_tray"
        elif start_minimized:
            show = "show_minimized"
        elif maximized and restore_window:
            show = "show_maximized"
        else:
            show = "show"
        assert calls == [
            *expected,
            show,
            "flush",
            "shutdown",
        ]
    else:
        assert "Could not load the main QML interface" in caplog.text
        assert calls == ["set_app_id", "create_application", "shutdown"]


@pytest.mark.parametrize(
    ("arguments", "tray_enabled", "qt_arguments"),
    [
        ([], False, []),
        (["--tray"], True, []),
        (["--tray", "-platform", "offscreen"], True, ["-platform", "offscreen"]),
    ],
)
def test_gui_cli_forwards_tray_flag_and_qt_arguments(
    mocker, arguments, tray_enabled, qt_arguments
):
    main = mocker.patch.object(app_module, "main", return_value=0)
    result = CliRunner().invoke(app_module.app, arguments)
    assert result.exit_code == 0, result.output
    main.assert_called_once_with(
        tray_enabled=tray_enabled,
        qt_arguments=[app_module.sys.argv[0], *qt_arguments],
        log_level=logging.INFO,
        start_minimized=False,
        restore_window=True,
        theme=None,
        offline=False,
        runtime=RuntimeOptions(),
    )


def test_gui_cli_forwards_launch_options(mocker):
    main = mocker.patch.object(app_module, "main", return_value=0)
    result = CliRunner().invoke(
        app_module.app,
        [
            "--tray",
            "--start-minimized",
            "--offline",
            "--theme",
            "dark",
            "--log-level",
            "debug",
            "--no-restore-window",
            "-platform",
            "offscreen",
        ],
    )
    assert result.exit_code == 0, result.output
    main.assert_called_once_with(
        tray_enabled=True,
        qt_arguments=[app_module.sys.argv[0], "-platform", "offscreen"],
        log_level=logging.DEBUG,
        start_minimized=True,
        restore_window=False,
        theme="dark",
        offline=True,
        runtime=RuntimeOptions(),
    )


@pytest.mark.parametrize(
    ("arguments", "environment", "level"),
    [
        (["--verbose"], {}, logging.DEBUG),
        (["--quiet"], {}, logging.WARNING),
        (["--quiet", "--quiet"], {}, logging.ERROR),
        (["--debug-qml"], {}, logging.DEBUG),
        (["--log-level", "error", "--verbose"], {}, logging.ERROR),
        ([], {"EDUESCALE_LOG_LEVEL": "WARNING"}, logging.WARNING),
    ],
)
def test_gui_cli_resolves_log_level_shortcuts(mocker, arguments, environment, level):
    main = mocker.patch.object(app_module, "main", return_value=0)
    result = CliRunner().invoke(app_module.app, arguments, env=environment)
    assert result.exit_code == 0, result.output
    assert main.call_args.kwargs["log_level"] == level


def test_gui_cli_builds_runtime_options(mocker, tmp_path):
    main = mocker.patch.object(app_module, "main", return_value=0)
    result = CliRunner().invoke(
        app_module.app,
        [
            "--log-format",
            "json",
            "--no-console-log",
            "--color",
            "never",
            "--data-dir",
            str(tmp_path / "data"),
            "--log-dir",
            str(tmp_path / "logs"),
            "--debug-qml",
        ],
    )
    assert result.exit_code == 0, result.output
    assert main.call_args.kwargs["runtime"] == RuntimeOptions(
        data_dir=(tmp_path / "data").resolve(),
        log_dir=(tmp_path / "logs").resolve(),
        log_format="json",
        console_log=False,
        color="never",
        debug_qml=True,
    )


def test_gui_cli_uses_desktop_environment_variables(mocker, tmp_path):
    main = mocker.patch.object(app_module, "main", return_value=0)
    result = CliRunner().invoke(
        app_module.app,
        [],
        env={
            "EDUESCALE_DATA_DIR": str(tmp_path / "data"),
            "EDUESCALE_LOG_DIR": str(tmp_path / "logs"),
            "EDUESCALE_THEME": "dark",
            "EDUESCALE_OFFLINE": "true",
            "EDUESCALE_DEBUG_QML": "true",
        },
    )
    assert result.exit_code == 0, result.output
    assert main.call_args.kwargs["runtime"] == RuntimeOptions(
        data_dir=(tmp_path / "data").resolve(),
        log_dir=(tmp_path / "logs").resolve(),
        debug_qml=True,
    )
    assert main.call_args.kwargs["offline"] is True
    assert main.call_args.kwargs["theme"] == "dark"
    assert main.call_args.kwargs["log_level"] == logging.DEBUG


def test_gui_cli_overrides_environment_with_explicit_options(mocker, tmp_path):
    main = mocker.patch.object(app_module, "main", return_value=0)
    result = CliRunner().invoke(
        app_module.app,
        [
            "--data-dir",
            str(tmp_path / "chosen"),
            "--log-file",
            str(tmp_path / "chosen.log"),
            "--theme",
            "light",
            "--no-offline",
            "--no-debug-qml",
        ],
        env={
            "EDUESCALE_DATA_DIR": str(tmp_path / "env"),
            "EDUESCALE_LOG_DIR": str(tmp_path / "env-logs"),
            "EDUESCALE_THEME": "dark",
            "EDUESCALE_OFFLINE": "true",
            "EDUESCALE_DEBUG_QML": "true",
        },
    )
    assert result.exit_code == 0, result.output
    assert main.call_args.kwargs["runtime"] == RuntimeOptions(
        data_dir=(tmp_path / "chosen").resolve(),
        log_file=(tmp_path / "chosen.log").resolve(),
    )
    assert main.call_args.kwargs["offline"] is False
    assert main.call_args.kwargs["theme"] == "light"
    assert main.call_args.kwargs["log_level"] == logging.INFO


def test_gui_cli_log_dir_overrides_environment_log_file(mocker, tmp_path):
    main = mocker.patch.object(app_module, "main", return_value=0)
    result = CliRunner().invoke(
        app_module.app,
        ["--log-dir", str(tmp_path / "logs")],
        env={"EDUESCALE_LOG_FILE": str(tmp_path / "env.log")},
    )
    assert result.exit_code == 0, result.output
    assert main.call_args.kwargs["runtime"].log_dir == (tmp_path / "logs").resolve()
    assert main.call_args.kwargs["runtime"].log_file is None


def test_gui_cli_uses_environment_log_file(mocker, tmp_path):
    main = mocker.patch.object(app_module, "main", return_value=0)
    result = CliRunner().invoke(
        app_module.app, [], env={"EDUESCALE_LOG_FILE": str(tmp_path / "app.log")}
    )
    assert result.exit_code == 0, result.output
    assert main.call_args.kwargs["runtime"].log_file == (tmp_path / "app.log").resolve()


@pytest.mark.parametrize("value", ["false", "0"])
def test_gui_cli_boolean_environment_can_disable_features(mocker, value):
    main = mocker.patch.object(app_module, "main", return_value=0)
    result = CliRunner().invoke(
        app_module.app,
        [],
        env={"EDUESCALE_OFFLINE": value, "EDUESCALE_DEBUG_QML": value},
    )
    assert result.exit_code == 0, result.output
    assert main.call_args.kwargs["offline"] is False
    assert main.call_args.kwargs["runtime"].debug_qml is False


@pytest.mark.parametrize(
    "environment",
    [
        {"EDUESCALE_OFFLINE": "invalid"},
        {"EDUESCALE_DEBUG_QML": "invalid"},
        {"EDUESCALE_THEME": "invalid"},
    ],
)
def test_gui_cli_rejects_invalid_desktop_environment(mocker, environment):
    main = mocker.patch.object(app_module, "main")
    result = CliRunner().invoke(app_module.app, [], env=environment)
    assert result.exit_code == 2
    main.assert_not_called()


def test_gui_cli_database_environment_and_override(mocker, tmp_path):
    check = mocker.patch.object(app_module, "run_checks", return_value=0)
    env_database = tmp_path / "env.sqlite3"
    explicit_database = tmp_path / "explicit.sqlite3"
    env_database.touch()
    explicit_database.touch()
    runner = CliRunner()
    env = {"EDUESCALE_DATABASE": str(env_database)}

    result = runner.invoke(app_module.app, ["--check"], env=env)
    assert result.exit_code == 0, result.output
    assert check.call_args.args[2] == env_database.resolve()

    result = runner.invoke(
        app_module.app, ["--check", "--database", str(explicit_database)], env=env
    )
    assert result.exit_code == 0, result.output
    assert check.call_args.args[2] == explicit_database.resolve()


def test_gui_cli_rejects_conflicting_log_environment(mocker, tmp_path):
    main = mocker.patch.object(app_module, "main")
    result = CliRunner().invoke(
        app_module.app,
        [],
        env={
            "EDUESCALE_LOG_FILE": str(tmp_path / "app.log"),
            "EDUESCALE_LOG_DIR": str(tmp_path / "logs"),
        },
    )
    assert result.exit_code == 2
    main.assert_not_called()


@pytest.mark.parametrize(
    "arguments",
    [
        ["--verbose", "--quiet"],
        ["--log-file", "a.log", "--log-dir", "logs"],
        ["--export", "out.xlsx"],
        ["--print-paths", "--check"],
    ],
)
def test_gui_cli_rejects_conflicting_console_options(mocker, arguments):
    main = mocker.patch.object(app_module, "main")
    result = CliRunner().invoke(app_module.app, arguments)
    assert result.exit_code == 2
    main.assert_not_called()


@pytest.mark.parametrize(
    ("flag", "function"),
    [
        ("--print-paths", "print_paths"),
        ("--open-logs", "open_logs"),
        ("--check", "run_checks"),
    ],
)
def test_gui_cli_console_commands_do_not_start_the_application(mocker, flag, function):
    main = mocker.patch.object(app_module, "main")
    command = mocker.patch.object(app_module, function, return_value=3)
    result = CliRunner().invoke(app_module.app, [flag])
    assert result.exit_code == 3
    command.assert_called_once()
    main.assert_not_called()


def test_gui_cli_headless_search_passes_files(mocker, tmp_path):
    search = tmp_path / "searches.json"
    search.write_text("{}", encoding="utf-8")
    database = tmp_path / "schools.sqlite3"
    database.touch()
    main = mocker.patch.object(app_module, "main")
    run = mocker.patch.object(app_module, "run_headless_export", return_value=0)
    result = CliRunner().invoke(
        app_module.app,
        [
            "--search",
            str(search),
            "--export",
            str(tmp_path / "out.xlsx"),
            "--database",
            str(database),
        ],
    )
    assert result.exit_code == 0, result.output
    run.assert_called_once_with(
        RuntimeOptions(),
        logging.INFO,
        search.resolve(),
        (tmp_path / "out.xlsx").resolve(),
        database.resolve(),
    )
    main.assert_not_called()


def test_gui_cli_rejects_invalid_search_file(mocker, tmp_path):
    result = CliRunner().invoke(
        app_module.app,
        ["--search", str(tmp_path / "missing.json"), "--export", "out.xlsx"],
    )
    assert result.exit_code == 2


@pytest.mark.parametrize(
    "arguments", [["--theme", "unknown"], ["--log-level", "unknown"]]
)
def test_gui_cli_rejects_invalid_option_values(mocker, arguments):
    main = mocker.patch.object(app_module, "main")
    result = CliRunner().invoke(app_module.app, arguments)
    assert result.exit_code != 0
    main.assert_not_called()


def test_gui_version_does_not_start_application(mocker):
    main = mocker.patch.object(app_module, "main")
    mocker.patch.object(
        app_module, "eduescale_application_version", return_value="1.2.3"
    )
    result = CliRunner().invoke(app_module.app, ["--version"])
    assert result.exit_code == 0
    assert "1.2.3" in result.output
    main.assert_not_called()


def test_gui_cli_propagates_startup_failure(mocker):
    mocker.patch.object(app_module, "main", return_value=1)
    assert CliRunner().invoke(app_module.app, ["--tray"]).exit_code == 1


@pytest.mark.parametrize("force_color", [False, True])
def test_gui_cli_help_does_not_start_application(mocker, monkeypatch, force_color):
    if force_color:
        monkeypatch.setenv("FORCE_COLOR", "1")
        monkeypatch.setenv("TERM", "xterm")
    else:
        monkeypatch.delenv("FORCE_COLOR", raising=False)
    main = mocker.patch.object(app_module, "main")
    result = CliRunner().invoke(app_module.app, ["--help"])
    assert result.exit_code == 0
    assert "--tray" in Text.from_ansi(result.output).plain
    main.assert_not_called()


def test_initialization_exception_is_logged_and_reraised(mocker, caplog):
    handlers = []
    previous_handler = lambda *_: None
    mocker.patch.object(app_module, "configure_logging", lambda: Path("eduescale.log"))
    mocker.patch.object(app_module, "configure_source_app_id", lambda: None)

    def install_handler(handler):
        handlers.append(handler)
        return previous_handler

    def initialize():
        raise RuntimeError("initialization failed")

    mocker.patch.object(app_module, "qInstallMessageHandler", install_handler)
    mocker.patch.object(
        app_module, "QtWebEngineQuick", SimpleNamespace(initialize=initialize)
    )
    with (
        caplog.at_level(logging.INFO, logger="eduescale"),
        pytest.raises(RuntimeError, match="initialization failed"),
    ):
        app_module.main()

    assert "EduEscale terminated unexpectedly" in caplog.text
    assert "initialization failed" in caplog.text
    assert handlers == [app_module.log_qt_message, previous_handler]


@pytest.mark.parametrize(
    ("font_id", "families", "expected"),
    [(-1, [], False), (1, ["Other"], False), (1, ["Roboto"], True)],
)
def test_application_font_requires_expected_family(mocker, font_id, families, expected):
    mocker.patch.object(
        app_module.QFontDatabase, "addApplicationFont", return_value=font_id
    )
    mocker.patch.object(
        app_module.QFontDatabase, "applicationFontFamilies", return_value=families
    )
    application = mocker.Mock()
    assert app_module.configure_application_font(application) is expected
    if expected:
        assert application.setFont.call_args.args[0].family() == "Roboto"
    else:
        application.setFont.assert_not_called()


@pytest.mark.parametrize(
    ("font_id", "families", "expected"),
    [(-1, [], False), (1, ["Other"], False), (1, ["Material Symbols Outlined"], True)],
)
def test_material_symbols_font_requires_expected_family(
    mocker, font_id, families, expected
):
    mocker.patch.object(
        app_module.QFontDatabase, "addApplicationFont", return_value=font_id
    )
    mocker.patch.object(
        app_module.QFontDatabase, "applicationFontFamilies", return_value=families
    )
    assert app_module.configure_material_symbols_font() is expected


def test_application_icon_rejects_missing_resource(mocker):
    mocker.patch.object(app_module, "resource_path", return_value="missing-icon.png")
    application = mocker.Mock()
    assert not app_module.configure_application_icon(application)
    application.setWindowIcon.assert_not_called()


def test_application_reports_migration_failure(mocker):
    handlers = []
    previous_handler = lambda *_: None
    mocker.patch.object(
        app_module,
        "qInstallMessageHandler",
        side_effect=lambda handler: handlers.append(handler) or previous_handler,
    )
    mocker.patch.object(app_module, "configure_source_app_id")
    mocker.patch.object(app_module, "register_basemap_scheme")
    mocker.patch.object(
        app_module, "QtWebEngineQuick", SimpleNamespace(initialize=lambda: None)
    )
    mocker.patch.object(
        app_module, "QQuickStyle", SimpleNamespace(setStyle=lambda _: None)
    )
    mocker.patch.object(app_module, "QApplication", return_value=mocker.Mock())
    mocker.patch.object(app_module, "QSettings", return_value=mocker.Mock())
    mocker.patch.object(
        app_module, "prepare_standard_paths", side_effect=OSError("migration failed")
    )
    critical = mocker.patch.object(app_module.QMessageBox, "critical")

    assert app_module.main() == 1
    assert "migration failed" in critical.call_args.args[2]
    assert "originales se han conservado" in critical.call_args.args[2]
    assert handlers == [app_module.log_qt_message, previous_handler]
