import ctypes
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtQuick import QQuickWindow

from eduescale.gui import application as app_module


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
    "window_loaded, tray_available, maximized, expected_exit",
    [(True, False, False, 0), (True, True, True, 0), (False, False, False, 1)],
)
def test_application_logs_startup_and_exit_or_load_failure(
    mocker, caplog, window_loaded, tray_available, maximized, expected_exit
):
    calls = []
    exit_callbacks = []
    icon = object()

    class FakeWindow:
        def create(self):
            calls.append("create")

        def setIcon(self, value):
            assert value is icon
            calls.append("set_icon")

        def show(self):
            calls.append("show")

        def showMaximized(self):
            calls.append("show_maximized")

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
        exec=lambda: (exit_callbacks[0](), 0)[1],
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
        SimpleNamespace(set_window=lambda window: calls.append("set_window"))
        if tray_available
        else None
    )
    mocker.patch.object(app_module, "configure_logging", lambda: Path("eduescale.log"))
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
    mocker.patch.object(app_module, "create_system_tray", lambda *_: tray)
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
        assert app_module.main(lambda: view_model) == expected_exit

    assert "Starting EduEscale" in caplog.text
    assert initial_properties[0]["visible"] is False
    if window_loaded:
        assert "EduEscale exited with code 0" in caplog.text
        expected = ["set_app_id", "create_application", "create", "set_icon"]
        if tray_available:
            expected.append("set_window")
        assert calls == [*expected, "show_maximized" if maximized else "show", "flush"]
    else:
        assert "Could not load the main QML interface" in caplog.text
        assert calls == ["set_app_id", "create_application", "shutdown"]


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
