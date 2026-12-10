import importlib
import os
from pathlib import Path

import PySide6
import pytest

from .qt_test_environment import isolate_qt_test_storage

_PYSIDE_DLL_SEARCH_HANDLES = []
if os.name == "nt":
    _PYSIDE_DLL_SEARCH_HANDLES.append(
        os.add_dll_directory(str(Path(PySide6.__file__).resolve().parent))
    )

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--use-gl=angle --use-angle=swiftshader --enable-webgl --enable-unsafe-swiftshader",
)


@pytest.fixture(scope="session")
def qapp_cls():
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtWebEngineQuick import QtWebEngineQuick
    from PySide6.QtWidgets import QApplication

    from eduescale.gui.adapters.basemap_scheme import register_basemap_scheme

    # Register Qt URL schemes before QApplication is created.
    importlib.import_module("eduescale.gui.adapters.resources")
    register_basemap_scheme()
    QtWebEngineQuick.initialize()
    QQuickStyle.setStyle("Universal")
    return QApplication


@pytest.fixture(scope="session", autouse=True)
def gui_application(qapp):
    isolate_qt_test_storage()
    return qapp
