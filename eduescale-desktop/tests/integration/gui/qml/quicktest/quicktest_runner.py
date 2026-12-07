import importlib
import sys
from pathlib import Path

from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtQuickTest import QUICK_TEST_MAIN_WITH_SETUP
from PySide6.QtWebEngineQuick import QtWebEngineQuick

from eduescale.gui.adapters.basemap_scheme import register_basemap_scheme

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
importlib.import_module("qt_test_environment").isolate_qt_test_storage()
importlib.import_module("eduescale.gui.adapters.resources")
register_basemap_scheme()
QtWebEngineQuick.initialize()
QQuickStyle.setStyle("Universal")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
settings_path = Path(sys.argv[1])
sys.argv = ["quicktest", "qrc:/eduescale/gui/qml/Main.qml", str(settings_path)]


class QuickTestSetup(QObject):
    def __init__(self):
        super().__init__()
        self.common = None

    @Slot(QQmlEngine)
    def qmlEngineAvailable(self, engine):
        engine.addImportPath("qrc:/eduescale/gui/qml")
        self.common = importlib.import_module("qml_smoke_common")
        engine.rootContext().setContextProperty("schoolWindow", self.common.window)
        engine.rootContext().setContextProperty("testSetup", self)

    @Slot(result=str)
    def clipboardText(self):
        return QGuiApplication.clipboard().text()

    @Slot("QVariantMap", result=bool)
    def selectSchool(self, details):
        return self.common.window.setProperty("selectedSchoolDetails", details)

    @Slot("QVariantList")
    def showTravelSuggestions(self, suggestions):
        if not QMetaObject.invokeMethod(
            self.common.window,
            "showTravelDistrictSuggestions",
            Q_ARG("QVariant", suggestions),
            Q_ARG("QVariant", None),
            Q_ARG("QVariant", None),
        ):
            raise RuntimeError("Could not show travel district suggestions")

    @Slot(result="QVariantList")
    def selectedDistrictCodes(self):
        codes = self.common.window.property("selectedDistrictCodes")
        return codes.toVariant() if hasattr(codes, "toVariant") else codes

    @Slot()
    def cleanupTestCase(self):
        if self.common is not None:
            self.common.view_model.shutdown()


raise SystemExit(
    QUICK_TEST_MAIN_WITH_SETUP(
        "eduescale",
        QuickTestSetup,
        ["quicktest", "-input", ".", "-o", "quicktest-results.txt,txt"],
        ".",
    )
)
