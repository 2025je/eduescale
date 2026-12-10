import json
import os
import sqlite3
import sys
import tracemalloc
from pathlib import Path

from PySide6.QtCore import Q_ARG, QMetaObject, QUrl

from eduescale.application.schools.school_map import school_id_for_record

from .qml_smoke_common import (
    child,
    disable_map_travel_suggestions,
    district_map,
    view_model,
    view_model_errors,
    wait_for_web_check,
)


def _record(index):
    longitude = -77.2 if index < 10000 else -76.7 if index < 12000 else -73.2
    latitude = -12.1 if index < 12000 else -3.7
    return {
        "codigo_local": str(index),
        "nombre": f"Colegio {index}",
        "gestion": "publica",
        "gestion_dependencia": "A1",
        "nivel": "primaria",
        "longitud": longitude,
        "latitud": latitude,
    }


def run(qtbot):
    count = int(os.environ["EDUESCALE_QML_STATE_PHASE"])
    path = Path(sys.argv[2]).parent / "large-schools.sqlite3"
    with sqlite3.connect(path) as database:
        database.execute(
            "CREATE TABLE records (region TEXT, province TEXT, district TEXT, payload TEXT)"
        )
        database.executemany(
            "INSERT INTO records VALUES (?, ?, ?, ?)",
            (("Lima", "Lima", "Lima", json.dumps(_record(i))) for i in range(count)),
        )

    disable_map_travel_suggestions(district_map)
    qtbot.waitUntil(lambda: district_map.property("mapReady"), timeout=35000)
    webview = child("districtMapWebView")
    first_id = school_id_for_record(_record(0))
    second_id = school_id_for_record(_record(10000))
    original_timestamp = path.stat().st_mtime_ns

    def move(longitude, latitude):
        camera = json.dumps({"longitude": longitude, "latitude": latitude, "zoom": 12})
        assert QMetaObject.invokeMethod(
            webview, "runJavaScript", Q_ARG(str, f"window.restoreMapCamera({camera})")
        )

    tracemalloc.start()
    try:
        view_model.setDataSource("offline")
        assert view_model.selectOfflineDatabase(
            QUrl.fromLocalFile(str(path)).toString()
        )
        qtbot.waitUntil(
            lambda: district_map.property("offlineSchoolLimitExceeded"),
            timeout=60000,
        )
        assert district_map.property("schoolPointCount") == 0
        assert child("offlineSchoolLimitNotice").property("visible")
        assert child("offlineSchoolLimitNotice").property("text") == (
            view_model.schoolLimitMessage
        )
        assert "10 000" in view_model.schoolLimitMessage

        move(-77.2, -12.1)
        qtbot.waitUntil(
            lambda: district_map.property("schoolPointCount") == 10000,
            timeout=30000,
        )
        assert not district_map.property("offlineSchoolLimitExceeded")
        wait_for_web_check(
            qtbot,
            webview,
            district_map,
            f"window.mapTestScripts.checkOfflineViewport(10000, {json.dumps(first_id)}, {json.dumps(second_id)}, 45000)",
            timeout=50000,
        )
        assert view_model._offline_map.details(first_id)["nivelGlifos"] == "P"

        move(-76.7, -12.1)
        qtbot.waitUntil(
            lambda: second_id in view_model._offline_map._details, timeout=30000
        )
        assert first_id not in view_model._offline_map._details
        assert len(view_model._offline_map._details) == 2000
        wait_for_web_check(
            qtbot,
            webview,
            district_map,
            f"window.mapTestScripts.checkOfflineViewport(2000, {json.dumps(second_id)}, {json.dumps(first_id)})",
        )

        move(-73.2, -3.7)
        qtbot.waitUntil(
            lambda: district_map.property("offlineSchoolLimitExceeded"), timeout=30000
        )
        assert district_map.property("schoolPointCount") == 0
        assert len(view_model._offline_map._details) == 0
        assert not view_model_errors
        assert path.stat().st_mtime_ns == original_timestamp
        runner = view_model._offline_map_runner
        temporary_path = Path(runner._directories[runner._active_session].name)
        view_model.setDataSource("online")
        qtbot.waitUntil(lambda: not temporary_path.exists(), timeout=10000)
        _, peak = tracemalloc.get_traced_memory()
        assert peak < 128 * 1024 * 1024, peak
    finally:
        tracemalloc.stop()
