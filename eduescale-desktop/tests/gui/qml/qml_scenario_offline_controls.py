import sys
from pathlib import Path

from PySide6.QtCore import (
    QMetaObject,
    QPointF,
    QUrl,
)
from qml_smoke_common import (
    application,
    child,
    clear_all_filters_button,
    filter_sets,
    progress_indicator,
    qml_value,
    scrape_runner,
    scroll_view,
    search_list_scrollbar,
    searches_card,
    source_bar,
    status_label,
    view_model,
    window,
)

from eduescale.gui.services.progress import ProgressMetrics


def run():
    window_content = window.contentItem()
    cancel_button = child("cancelScrapeButton")
    online_scroll_heights = {}
    for width, height in ((560, 600), (1280, 720), (1920, 1080)):
        window.resize(width, height)
        application.processEvents()
        online_scroll_heights[width, height] = scroll_view.property("height")
    data_source_combo = child("dataSourceCombo")
    offline_database_controls = child("offlineDatabaseControls")
    assert data_source_combo.property("currentText") == "ESCALE en línea"
    window.resize(1280, 720)
    application.processEvents()
    many_searches = []
    for index in range(24):
        many_searches.append(
            {
                "name": "Búsqueda de prueba " + str(index + 1),
                "regionCode": "test-" + str(index + 1),
                "provinceCode": "",
                "districtCode": "",
                "regionLabel": "Región de prueba " + str(index + 1),
                "provinceLabel": "",
                "districtLabel": "",
                "management": "publica",
                "level": "primaria",
            }
        )
    view_model.savedSearchesLoaded.emit(many_searches)
    application.processEvents()
    assert search_list_scrollbar.property("visible")
    view_model.setDataSource("offline")
    application.processEvents()
    assert view_model.dataSource == "offline"
    assert data_source_combo.property("currentIndex") == 1
    assert data_source_combo.property("displayText") == "Base offline", (
        data_source_combo.property("currentIndex"),
        data_source_combo.property("displayText"),
    )
    assert offline_database_controls.property("visible")
    assert child("selectOfflineDatabaseButton").property("visible")
    assert child("updateOfflineDatabaseButton").property("visible")
    child("selectOfflineDatabaseButton").click()
    application.processEvents()
    open_dialog = child("offlineDatabaseOpenDialog")
    assert open_dialog.property("visible")
    assert QMetaObject.invokeMethod(open_dialog, "close")
    application.processEvents()
    assert not view_model.offlineDatabaseAvailable
    child("updateOfflineDatabaseButton").click()
    application.processEvents()
    save_dialog = child("offlineDatabaseSaveDialog")
    assert save_dialog.property("visible")
    assert QMetaObject.invokeMethod(save_dialog, "close")
    application.processEvents()
    for width, height in ((560, 600), (1280, 720), (1920, 1080)):
        window.resize(width, height)
        application.processEvents()
        assert (
            scroll_view.property("height") >= online_scroll_heights[width, height] - 1
        )
        viewport = scroll_view.property("contentItem")
        source_bottom_in_content = source_bar.mapToItem(
            viewport, QPointF(0, source_bar.height())
        ).y()
        assert source_bottom_in_content <= scroll_view.property("contentHeight") + 1
        viewport.setProperty(
            "contentY",
            max(
                0,
                scroll_view.property("contentHeight")
                - scroll_view.property("availableHeight"),
            ),
        )
        application.processEvents()
        source_visible_bottom = source_bar.mapToItem(
            scroll_view, QPointF(0, source_bar.height())
        ).y()
        assert source_visible_bottom <= scroll_view.property("height") + 1, (
            width,
            height,
            source_visible_bottom,
            scroll_view.property("height"),
            scroll_view.property("contentHeight"),
            viewport.property("contentY"),
        )
    window.resize(1280, 720)
    application.processEvents()
    update_path = Path(sys.argv[2]).parent / "update-test.sqlite3"
    assert view_model.updateOfflineDatabase(
        QUrl.fromLocalFile(str(update_path)).toString()
    )
    application.processEvents()
    assert progress_indicator.property("visible")
    assert progress_indicator.property("indeterminate")
    assert status_label.property("visible")
    assert "Descargando la base" in status_label.property("text")
    assert cancel_button.property("visible")
    assert (
        cancel_button.mapToItem(
            window_content, QPointF(0, cancel_button.property("height"))
        ).y()
        <= window.height() + 1
    )
    scrape_runner.progressChanged.emit(
        ProgressMetrics(received=30, total=100, unique=28, pages=2)
    )
    application.processEvents()
    assert not progress_indicator.property("indeterminate")
    assert progress_indicator.property("value") == 30
    assert progress_indicator.property("to") == 100
    assert "30 de 100" in status_label.property("text")
    cancel_button.click()
    application.processEvents()
    assert scrape_runner.cancel_calls == 1
    assert not cancel_button.property("enabled")
    scrape_runner.cancelled.emit()
    application.processEvents()
    assert not progress_indicator.property("visible")
    assert not cancel_button.property("visible")
    offline_controls_top = offline_database_controls.mapToItem(
        source_bar,
        QPointF(0, 0),
    ).y()
    offline_controls_bottom = offline_database_controls.mapToItem(
        source_bar,
        QPointF(0, offline_database_controls.property("height")),
    ).y()
    assert offline_controls_top >= 0
    assert offline_controls_bottom <= source_bar.property("height") + 1
    source_top = source_bar.mapToItem(window_content, QPointF(0, 0)).y()
    assert source_bar.parentItem() == child("searchSidebar")
    assert (
        source_top
        >= searches_card.mapToItem(
            window_content, QPointF(0, searches_card.height())
        ).y()
    )
    assert scroll_view.property("height") >= online_scroll_heights[1280, 720] - 1
    assert (
        source_bar.mapToItem(
            scroll_view.property("contentItem"), QPointF(0, source_bar.height())
        ).y()
        <= scroll_view.property("contentHeight") + 1
    )
    assert not child("scrapeButton").property("enabled")
    assert clear_all_filters_button.property("enabled")
    clear_all_filters_button.click()
    application.processEvents()
    assert filter_sets.property("count") == 0
    assert window.property("mapLevel") == "department"
    assert qml_value(window, "selectedDepartmentCodes") == []
    assert qml_value(window, "selectedProvinceCodes") == []
    assert qml_value(window, "selectedDistrictCodes") == []
    for control_name in (
        "publicManagement",
        "privateManagement",
        "primaryLevel",
        "secondaryLevel",
        "cetproLevel",
    ):
        assert not child(control_name).property("checked")
    assert child("departmentCombo").property("currentIndex") == 0
    assert child("provinceCombo").property("currentIndex") == 0
    assert child("districtCombo").property("currentIndex") == 0
    assert not clear_all_filters_button.property("enabled")


if __name__ == "__main__":
    try:
        run()
    finally:
        view_model.shutdown()
