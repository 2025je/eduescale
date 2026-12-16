import sys
from pathlib import Path

from PySide6.QtCore import Q_ARG, QMetaObject

from .qml_smoke_common import (
    child,
    download_runner,
    export_runner,
    live_map_bridge,
    qml_value,
    school_locations,
    school_record,
    view_model,
    window,
)


def run(qtbot):
    child("locationTabs").setProperty("currentIndex", 1)
    qtbot.waitUntil(lambda: child("locationTabs").property("currentIndex") == 1)
    for name, options_name, code in (
        ("departmentCombo", "regions", "15"),
        ("provinceCombo", "provinces", "1501"),
        ("districtCombo", "districts", "150101"),
    ):
        combo = child(name)
        qtbot.waitUntil(
            lambda code=code, options_name=options_name: any(
                option["code"] == code for option in qml_value(view_model, options_name)
            ),
            timeout=5000,
        )
        options = qml_value(view_model, options_name)
        index = next(
            index for index, option in enumerate(options) if option["code"] == code
        )
        combo.setProperty("currentIndex", index)
        assert QMetaObject.invokeMethod(combo, "activated", Q_ARG(int, index))
        qtbot.waitUntil(
            lambda combo=combo, code=code: combo.property("currentValue") == code
        )

    child("publicManagement").setProperty("checked", True)
    child("primaryLevel").setProperty("checked", True)
    assert QMetaObject.invokeMethod(window, "addFilterSet")
    live_schools_map = child("liveSchoolsMap")
    live_schools_map.setProperty("travelHasOrigin", True)
    live_schools_map.setProperty("travelOriginDistrict", "Lima · Lima · Lima")
    live_schools_map.setProperty("travelOriginCriterion", "Plaza de Armas")
    child("scrapeButton").click()
    qtbot.waitUntil(lambda: child("schoolWizardReviewPage").property("visible"))
    with qtbot.waitSignal(download_runner.started, timeout=5000):
        child("startSearchButton").click()
    assert view_model.operationRunning
    assert download_runner.started_requests[0][1][0].district_code == "150101"

    with qtbot.waitSignal(view_model.schoolLocationsReceived, timeout=5000):
        download_runner.schoolsReceived.emit([school_record])
    assert len(school_locations) == 1
    assert QMetaObject.invokeMethod(
        live_map_bridge,
        "selectSchoolFromWeb",
        Q_ARG("QVariant", school_locations[0]["schoolId"]),
    )
    qtbot.waitUntil(
        lambda: child("schoolDetailsName").property("text") == "Colegio Ejemplo"
    )

    database_path = Path(sys.argv[2]).parent / "schools.sqlite3"
    with qtbot.waitSignal(view_model.schoolSearchCompleted, timeout=5000):
        download_runner.completed.emit(str(database_path), 1, 1, 1)
    assert view_model.property("exportsAvailable")
    output_path = database_path.with_suffix(".xlsx")
    view_model.exportExcelFile(output_path.as_uri())
    assert export_runner.started_requests[-1] == ("excel", database_path, output_path)
