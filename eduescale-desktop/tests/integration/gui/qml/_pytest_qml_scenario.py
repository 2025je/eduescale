import importlib
import os
import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths


def test_qml_scenario(qapp, qtbot, qtlog, monkeypatch):
    scenario = os.environ["EDUESCALE_QML_SCENARIO"]
    settings_path = os.environ["EDUESCALE_QML_SETTINGS"]
    assets_path = Path(__file__).parents[4] / "eduescale" / "gui" / "assets"
    monkeypatch.setattr(
        sys,
        "argv",
        ["pytest", "qrc:/eduescale/gui/qml/Main.qml", settings_path, str(assets_path)],
    )
    common = importlib.import_module(".qml_smoke_common", package=__package__)
    module = importlib.import_module(f".qml_scenario_{scenario}", package=__package__)
    try:
        cache_root = Path(
            QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.CacheLocation
            )
        )
        storage_root = Path(
            QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.AppDataLocation
            )
        )
        for name in ("districtMapWebView", "liveSchoolsMapWebView"):
            webview = common.window.findChild(common.QObject, name)
            if name == "districtMapWebView" and scenario == "startup":
                assert webview is None
                continue
            assert webview is not None
            profile = webview.property("profile")
            assert Path(profile.property("cachePath")).is_relative_to(cache_root)
            assert Path(profile.property("persistentStoragePath")).is_relative_to(
                storage_root
            )
        module.run(qtbot)
    finally:
        if scenario != "logs":
            common.view_model.shutdown()

    messages = "\n".join(record.message for record in qtlog.records)
    assert not any(
        "LayersPanel.qml:" in record.message
        and "Unable to assign [undefined] to QString" in record.message
        for record in qtlog.records
    )
    if scenario == "offline_launch":
        assert "AJAXError" not in messages
        assert "TypeError" not in messages
    for warning in (
        'Binding loop detected for property "height"',
        'Binding loop detected for property "contentHeight"',
        "Could not convert argument",
        "Cannot anchor to an item that isn't a parent or sibling",
        'unknown property "updateable"',
        'source "schools-live" not found',
        "Cannot read property 'exportsAvailable' of null",
        "operationRunning' of null",
        "exportHistory' of null",
        "roadGraph' of null",
        "Cannot set ",
        "QML WebEngineProfile: Please use WebEngineProfilePrototype",
    ):
        assert warning not in messages
