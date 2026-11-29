import sys
from pathlib import Path

from PySide6.QtCore import Q_ARG, QMetaObject
from qml_smoke_common import (
    application,
    child,
    export_runner,
    live_map_bridge,
    school_locations,
    school_record,
    scrape_runner,
    view_model,
    window,
)


def run():
    child("comboLocationTab").click()
    application.processEvents()
    for name in ("departmentCombo", "provinceCombo", "districtCombo"):
        combo = child(name)
        combo.setProperty("currentIndex", 1)
        assert QMetaObject.invokeMethod(combo, "activated", Q_ARG(int, 1))
        application.processEvents()

    child("publicManagement").setProperty("checked", True)
    child("primaryLevel").setProperty("checked", True)
    assert QMetaObject.invokeMethod(window, "addFilterSet")
    child("scrapeButton").click()
    application.processEvents()
    assert child("schoolWizardReviewPage").property("visible")
    child("startSearchButton").click()
    application.processEvents()
    assert view_model.scrapeRunning
    assert scrape_runner.started_requests[0][1][0].district_code == "150101"

    scrape_runner.schoolsReceived.emit([school_record])
    application.processEvents()
    assert len(school_locations) == 1
    assert QMetaObject.invokeMethod(
        live_map_bridge,
        "selectSchoolFromWeb",
        Q_ARG("QVariant", school_locations[0]["schoolId"]),
    )
    application.processEvents()
    assert child("schoolDetailsName").property("text") == "Colegio Ejemplo"

    database_path = Path(sys.argv[2]).parent / "schools.sqlite3"
    scrape_runner.completed.emit(str(database_path), 1, 1, 1)
    application.processEvents()
    assert view_model.property("exportsAvailable")
    output_path = database_path.with_suffix(".xlsx")
    view_model.exportExcelFile(output_path.as_uri())
    assert export_runner.started_requests[-1] == ("excel", database_path, output_path)


if __name__ == "__main__":
    try:
        run()
    finally:
        view_model.shutdown()
