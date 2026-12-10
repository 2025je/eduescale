from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths

from .qml_smoke_common import (
    child,
    instrument_map,
    live_schools_map,
    qml_value,
    wait_for_web_condition,
    window,
)


def run(qtbot):
    assert window.findChild(QObject, "liveSchoolsMapWebView") is None
    batches = []
    live_schools_map.schoolLocationsBatchSent.connect(batches.append)
    live_schools_map.appendSchoolLocations(
        [
            {
                "schoolId": "school",
                "nombre": "Colegio",
                "latitud": -12.05,
                "longitud": -77.03,
            }
        ]
    )
    assert live_schools_map.property("schoolPointCount") == 1
    assert not batches

    assert window.setProperty("workflowStep", 2)
    qtbot.waitUntil(
        lambda: window.findChild(QObject, "liveSchoolsMapWebView") is not None,
        timeout=10000,
    )
    webview = child("liveSchoolsMapWebView")
    profile = webview.property("profile")
    cache_root = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.CacheLocation
    )
    storage_root = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppDataLocation
    )
    assert Path(profile.property("cachePath")).is_relative_to(Path(cache_root))
    assert Path(profile.property("persistentStoragePath")).is_relative_to(
        Path(storage_root)
    )
    instrument_map(webview)
    qtbot.waitUntil(lambda: live_schools_map.property("mapReady"), timeout=35000)
    qtbot.waitUntil(lambda: batches == [1], timeout=10000)
    assert not qml_value(live_schools_map, "pendingSchoolBatches")
    wait_for_web_condition(
        qtbot,
        webview,
        live_schools_map,
        "schoolLayer.features.length === 1 && schoolLayer.features[0].id === 'school'",
        "El colegio pendiente no llegó al mapa",
    )
    assert window.setProperty("workflowStep", 0)
    assert window.setProperty("workflowStep", 2)
    assert window.findChild(QObject, "liveSchoolsMapWebView") == webview
    assert live_schools_map.property("schoolPointCount") == 1
