import sys
import time
from pathlib import Path

from PySide6.QtCore import Q_ARG, QMetaObject
from qml_smoke_common import (
    application,
    child,
    export_runner,
    live_map_bridge,
    qml_value,
    school_locations,
    school_record,
    scrape_runner,
    view_model,
    window,
)


def run():
    child("locationTabs").setProperty("currentIndex", 1)
    application.processEvents()
    assert child("locationTabs").property("currentIndex") == 1
    for name, options_name, code in (
        ("departmentCombo", "regions", "15"),
        ("provinceCombo", "provinces", "1501"),
        ("districtCombo", "districts", "150101"),
    ):
        combo = child(name)
        deadline = time.monotonic() + 5
        options = qml_value(view_model, options_name)
        while (
            not any(option["code"] == code for option in options)
            and time.monotonic() < deadline
        ):
            application.processEvents()
            time.sleep(0.025)
            options = qml_value(view_model, options_name)
        index = next(
            index for index, option in enumerate(options) if option["code"] == code
        )
        combo.setProperty("currentIndex", index)
        assert QMetaObject.invokeMethod(combo, "activated", Q_ARG(int, index))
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
