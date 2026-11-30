import json
import sys
import time
from pathlib import Path

from PySide6.QtCore import (
    Q_ARG,
    QMetaObject,
    QObject,
    QPointF,
)
from PySide6.QtGui import QImageReader
from qml_smoke_common import (
    action_bar,
    action_buttons,
    action_surface,
    add_filter_button_label,
    application,
    brand_logo,
    brand_title,
    child,
    clear_all_filters_button,
    combo_location_tab,
    combo_location_tab_indicator,
    combo_location_tab_label,
    criteria_card,
    dashboard_header,
    dashboard_shell,
    department_combo,
    district_combo,
    district_map,
    district_webview,
    download_button,
    eduescale_dialog,
    empty_state,
    excel_dialog,
    filter_grid,
    filter_sets,
    help_text,
    history_button,
    history_dialog,
    live_map_style_selector,
    location_tabs,
    logs_button,
    map_advance_button,
    map_advance_button_label,
    map_back_button,
    map_clear_button,
    map_clear_button_label,
    map_level_label,
    map_location_tab,
    map_location_tab_indicator,
    map_location_tab_label,
    map_profile,
    map_style_selector,
    offline_database_summary_dialog,
    pdf_dialog,
    progress_indicator,
    province_combo,
    qml_value,
    school_wizard_page,
    school_wizard_review_page,
    scrape_button_label,
    scroll_view,
    search_list_scrollbar,
    search_list_view,
    search_workspace,
    searches_card,
    select_map_codes,
    selected_district_count,
    selection_controls,
    source_bar,
    source_label,
    status_label,
    theme_selector,
    vertical_scrollbar,
    view_model,
    wait_for_map_count,
    window,
)


def run():
    history_button.click()
    application.processEvents()
    assert history_dialog.property("visible")
    assert child("exportHistoryWarning").property("visible") is False
    child("closeExportHistoryButton").click()
    application.processEvents()
    assert not offline_database_summary_dialog.property("visible")
    assert district_map.property("featureCount") == view_model.property("districtCount")
    deadline = time.monotonic() + 35
    while (
        not district_map.property("mapReady")
        and not district_map.property("loadingError")
        and time.monotonic() < deadline
    ):
        application.processEvents()
        time.sleep(0.025)
    assert district_map.property("mapReady"), (
        district_map.property("loadingError"),
        district_webview.property("url"),
        district_webview.property("loading"),
        district_webview.property("loadProgress"),
    )
    assert map_profile.property("storageName") == "eduescale-map"
    assert map_profile.property("httpUserAgent") == (
        "EduEscaleDesktop/1.0 (+https://github.com/2025je/eduescale)"
    )
    assert map_style_selector.property("count") == 8
    assert map_style_selector.property("currentText") == "Estándar OSM"
    assert live_map_style_selector.property("currentText") == "Estándar OSM"
    assert map_style_selector.property("enabled")
    assert map_style_selector.property("width") == 148
    assert map_style_selector.property("height") <= 40
    assert map_style_selector.property("background").property("color").alpha() == 255
    for popup_name in (
        "departmentComboPopup",
        "provinceComboPopup",
        "districtComboPopup",
        "mapStyleSelectorPopup",
    ):
        popup = window.findChild(QObject, popup_name)
        assert popup is not None
        assert popup.property("background").property("color").name() == "#ffffff"
        assert popup.property("background").property("radius") == 8
    map_style_popup = window.findChild(QObject, "mapStyleSelectorPopup")
    assert QMetaObject.invokeMethod(map_style_popup, "open")
    application.processEvents()
    assert map_style_popup.property("visible")
    assert QMetaObject.invokeMethod(map_style_popup, "close")
    application.processEvents()
    hierarchy_path = Path(sys.argv[3]) / "districts_map_hierarchy.json"
    department_features = json.loads(hierarchy_path.read_text(encoding="utf-8"))[
        "departments"
    ]["features"]
    department_coordinates = []

    def collect_coordinates(value):
        if isinstance(value[0], (int, float)):
            department_coordinates.append(value)
            return
        for coordinate in value:
            collect_coordinates(coordinate)

    for feature in department_features:
        collect_coordinates(feature["geometry"]["coordinates"])
    department_bounds = (
        min(point[0] for point in department_coordinates),
        min(point[1] for point in department_coordinates),
        max(point[0] for point in department_coordinates),
        max(point[1] for point in department_coordinates),
    )
    map_bounds = json.loads(district_map.property("mapBoundsJson"))
    assert district_map.property("mapZoom") <= 4, district_map.property("mapZoom")
    assert district_map.property("mapMinimumZoom") == 1
    assert map_bounds[0][0] <= department_bounds[0], (map_bounds, department_bounds)
    assert map_bounds[0][1] <= department_bounds[1], (map_bounds, department_bounds)
    assert map_bounds[1][0] >= department_bounds[2], (map_bounds, department_bounds)
    assert map_bounds[1][1] >= department_bounds[3], (map_bounds, department_bounds)
    assert len(qml_value(view_model, "mapDepartmentMetadata")) == 25
    assert len(qml_value(view_model, "mapProvinceMetadata")) == 196
    assert qml_value(window, "mapLevel") == "department"
    assert map_level_label.property("text") == "Paso 1 de 3 · Departamentos"
    wait_for_map_count(district_map, 25)
    assert location_tabs.property("currentIndex") == 0
    assert map_location_tab.property("text") == "Mapa"
    assert combo_location_tab.property("text") == "Por ubicación"
    assert map_location_tab_indicator.property("visible")
    assert not combo_location_tab_indicator.property("visible")
    assert map_location_tab_label.property("color").name() == "#174c39"
    assert combo_location_tab_label.property("color").name() == "#1a1a1a"
    assert map_advance_button_label.property("color").name() == "#4d5852"
    assert map_clear_button_label.property("color").name() == "#4d5852"
    assert add_filter_button_label.property("color").name() == "#4d5852"
    assert scrape_button_label.property("color").name() == "#4d5852"
    assert department_combo.property("enabled")
    assert department_combo.property("count") == 3

    combo_location_tab.click()
    application.processEvents()
    assert location_tabs.property("currentIndex") == 1
    assert not map_location_tab_indicator.property("visible")
    assert combo_location_tab_indicator.property("visible")
    assert map_location_tab_label.property("color").name() == "#1a1a1a"
    assert combo_location_tab_label.property("color").name() == "#174c39"
    department_combo.setProperty("currentIndex", 1)
    assert QMetaObject.invokeMethod(department_combo, "activated", Q_ARG(int, 1))
    application.processEvents()
    assert province_combo.property("enabled")
    assert province_combo.property("count") == 2
    province_combo.setProperty("currentIndex", 1)
    assert QMetaObject.invokeMethod(province_combo, "activated", Q_ARG(int, 1))
    application.processEvents()
    assert district_combo.property("enabled")
    assert district_combo.property("count") == 2
    district_combo.setProperty("currentIndex", 1)
    assert QMetaObject.invokeMethod(district_combo, "activated", Q_ARG(int, 1))
    application.processEvents()
    assert district_combo.property("currentValue") == "150101"
    assert selected_district_count.property("text") == "1 distritos"
    map_location_tab.click()
    application.processEvents()
    assert location_tabs.property("currentIndex") == 0
    assert selected_district_count.property("text") == "Todo el Perú"

    select_map_codes(district_webview, district_map, ("15", "13"))
    assert qml_value(window, "selectedDepartmentCodes") == ["15", "13"]
    assert qml_value(district_map, "selectedCodes") == ["15", "13"]
    assert QMetaObject.invokeMethod(
        window,
        "updateMapSelection",
        Q_ARG("QVariant", "province"),
        Q_ARG("QVariant", ["1501"]),
    )
    assert qml_value(window, "selectedDepartmentCodes") == ["15", "13"]
    assert window.property("filterNotice") == (
        "La selección del mapa no coincide con el nivel actual."
    )
    assert map_advance_button.property("enabled")
    map_advance_button.click()
    application.processEvents()
    expected_province_count = sum(
        province["departmentCode"] in {"13", "15"}
        for province in qml_value(view_model, "mapProvinceMetadata").values()
    )
    wait_for_map_count(district_map, expected_province_count)
    assert qml_value(window, "mapLevel") == "province"

    select_map_codes(district_webview, district_map, ("1501", "1301"))
    assert qml_value(window, "selectedProvinceCodes") == ["1501", "1301"]
    map_advance_button.click()
    application.processEvents()
    expected_district_count = sum(
        code[:4] in {"1301", "1501"} for code in qml_value(view_model, "districtCodes")
    )
    wait_for_map_count(district_map, expected_district_count)
    select_map_codes(district_webview, district_map, ("150101", "130112"))
    assert qml_value(window, "selectedDistrictCodes") == ["150101", "130112"]
    assert qml_value(district_map, "selectedCodes") == ["150101", "130112"]

    map_back_button.click()
    application.processEvents()
    wait_for_map_count(district_map, expected_province_count)
    assert qml_value(district_map, "selectedCodes") == ["1501", "1301"]
    map_advance_button.click()
    application.processEvents()
    wait_for_map_count(district_map, expected_district_count)
    assert qml_value(district_map, "selectedCodes") == ["150101", "130112"]

    map_clear_button.click()
    application.processEvents()
    wait_for_map_count(district_map, 25)
    assert qml_value(window, "mapLevel") == "department"
    assert qml_value(window, "selectedDepartmentCodes") == []
    assert qml_value(window, "selectedProvinceCodes") == []
    assert qml_value(window, "selectedDistrictCodes") == []
    assert qml_value(district_map, "selectedCodes") == []
    assert department_combo.property("currentIndex") == 0
    assert province_combo.property("currentIndex") == 0
    assert district_combo.property("currentIndex") == 0
    assert brand_title.property("font").family() in (
        "Segoe UI Variable",
        "Segoe UI",
        "Roboto",
    )
    logo_source = brand_logo.property("source")
    assert QImageReader(":" + logo_source.path()).canRead()
    assert download_button.property("text").startswith("Revisar ")
    assert window.findChild(QObject, "downloadExcelButton") is None
    assert window.findChild(QObject, "downloadPdfButton") is None
    assert window.findChild(QObject, "downloadEduEscaleButton") is None
    assert not progress_indicator.property("visible")
    assert not status_label.property("visible")
    assert not school_wizard_review_page.property("visible")
    assert not school_wizard_page.property("visible")
    assert source_bar.property("visible")
    assert source_label.property("visible")
    assert "Fuente: Padrón de IIEE de ESCALE" in source_label.property("text")
    assert not excel_dialog.property("visible")
    assert not pdf_dialog.property("visible")
    assert not eduescale_dialog.property("visible")
    assert excel_dialog.property("defaultSuffix") == "xlsx"
    assert pdf_dialog.property("defaultSuffix") == "pdf"
    assert eduescale_dialog.property("defaultSuffix") == "eduescale"

    online_scroll_heights = {}
    for width, height in (
        (560, 600),
        (1280, 720),
        (1366, 768),
        (1600, 900),
        (1920, 1080),
    ):
        window.resize(width, height)
        application.processEvents()
        online_scroll_heights[width, height] = scroll_view.property("height")

        expected_columns = 1 if width < 720 else 2
        expected_workspace_columns = 1 if width < 1100 else 2
        expected_action_columns = 2 if width < 900 else 3 if width < 1200 else 4
        assert filter_grid.property("columns") == expected_columns, (
            width,
            filter_grid.property("columns"),
        )
        assert search_workspace.property("columns") == expected_workspace_columns, (
            width,
            search_workspace.property("columns"),
        )
        assert action_buttons.property("columns") == expected_action_columns
        page_has_overflow = (
            scroll_view.property("contentHeight")
            > scroll_view.property("availableHeight") + 1
        )
        assert vertical_scrollbar.property("visible") == page_has_overflow
        assert vertical_scrollbar.property("interactive")
        list_has_overflow = (
            search_list_view.property("contentHeight")
            > search_list_view.property("height") + 1
        )
        assert search_list_scrollbar.property("visible") == list_has_overflow
        assert search_list_scrollbar.property("interactive")
        page_scrollbar_right = vertical_scrollbar.mapToItem(
            scroll_view,
            QPointF(vertical_scrollbar.property("width"), 0),
        ).x()
        list_scrollbar_right = search_list_scrollbar.mapToItem(
            search_list_view,
            QPointF(search_list_scrollbar.property("width"), 0),
        ).x()
        assert page_scrollbar_right >= scroll_view.property("width") - 1, (
            width,
            page_scrollbar_right,
            scroll_view.property("width"),
        )
        assert list_scrollbar_right >= search_list_view.property("width") - 1, (
            width,
            list_scrollbar_right,
            search_list_view.property("width"),
        )
        assert not status_label.property("visible")
        assert filter_grid.property("width") > 0
        assert help_text.property("width") <= filter_grid.property("width") + 1
        criteria_top = criteria_card.mapToItem(search_workspace, QPointF(0, 0))
        searches_top = searches_card.mapToItem(search_workspace, QPointF(0, 0))
        criteria_bottom = criteria_card.mapToItem(
            search_workspace,
            QPointF(0, criteria_card.property("height")),
        )
        criteria_right = criteria_card.mapToItem(
            search_workspace,
            QPointF(criteria_card.property("width"), 0),
        ).x()
        if expected_workspace_columns == 2:
            assert abs(criteria_top.y() - searches_top.y()) <= 1
            assert criteria_right <= searches_top.x() + 1
        else:
            assert criteria_bottom.y() <= searches_top.y() + 1
        assert empty_state.property("visible")
        window_content = window.contentItem()
        scroll_top = scroll_view.mapToItem(window_content, QPointF(0, 0)).y()
        header_bottom = dashboard_header.mapToItem(
            window_content,
            QPointF(0, dashboard_header.property("height")),
        ).y()
        review_button_bottom = download_button.mapToItem(
            action_surface,
            QPointF(0, download_button.property("height")),
        ).y()
        action_bottom = action_bar.mapToItem(
            window_content,
            QPointF(0, action_bar.property("height")),
        ).y()
        dashboard_bottom = dashboard_shell.mapToItem(
            window_content,
            QPointF(0, dashboard_shell.property("height")),
        ).y()
        assert scroll_top >= header_bottom
        assert source_bar.parentItem() == child("searchSidebar")
        assert (
            source_bar.mapToItem(
                scroll_view.property("contentItem"), QPointF(0, source_bar.height())
            ).y()
            <= scroll_view.property("contentHeight") + 1
        )
        assert source_bar.property("width") <= searches_card.property("width") + 1
        assert action_surface.property("height") - review_button_bottom >= 22, (
            action_surface.property("height"),
            review_button_bottom,
        )
        assert abs(action_bottom - dashboard_bottom) <= 1
        if height >= 720:
            assert district_map.property("height") >= 300, (
                width,
                height,
                district_map.property("height"),
            )
        assert action_bottom <= window.height() + 1, (
            width,
            height,
            action_bottom,
            window.height(),
        )
        assert source_label.property("width") > 0, (
            width,
            source_label.property("width"),
            source_bar.property("width"),
            window.property("workflowStep"),
        )
        assert download_button.property("visible")
        for button in (download_button,):
            assert button.property("visible")
            assert button.property("height") >= 40
            assert button.property("height") <= 44, (
                button.objectName(),
                button.property("height"),
            )
            assert button.property("x") + button.property("width") <= (
                action_buttons.property("width") + 1
            )
            assert button.property("y") + button.property("height") <= (
                action_buttons.property("height") + 1
            )
        assert download_button.property("width") > 0
        assert history_button.property("visible")
        history_left = history_button.mapToItem(dashboard_header, QPointF(0, 0)).x()
        logs_right = logs_button.mapToItem(
            dashboard_header,
            QPointF(logs_button.property("width"), 0),
        ).x()
        assert history_left >= logs_right - 1
        assert district_map.property("x") >= 0
        assert district_map.property("width") > 0
        assert (
            district_map.property("x") + district_map.property("width")
            <= filter_grid.property("width") + 1
        )
        if filter_grid.property("columns") == 2:
            map_right = district_map.mapToItem(
                filter_grid,
                QPointF(district_map.property("width"), 0),
            ).x()
            controls_left = selection_controls.mapToItem(
                filter_grid,
                QPointF(0, 0),
            ).x()
            controls_right = selection_controls.mapToItem(
                filter_grid,
                QPointF(selection_controls.property("width"), 0),
            ).x()
            assert map_right <= controls_left + 1
            assert controls_right <= filter_grid.property("width") + 1
            for control in (
                map_clear_button,
                child("addFilterSetButton"),
                clear_all_filters_button,
            ):
                control_right = control.mapToItem(
                    selection_controls,
                    QPointF(control.property("width"), 0),
                ).x()
                assert control_right <= selection_controls.property("width") + 1, (
                    control.objectName(),
                    control_right,
                    selection_controls.property("width"),
                )
        if width == 1280 and height == 720:
            viewport = scroll_view.property("contentItem")
            viewport_height = scroll_view.property("availableHeight")
            visible_controls = (
                map_level_label,
                map_advance_button,
                child("publicManagement"),
                child("publicConventionManagement"),
                child("privateManagement"),
                child("initialLevel"),
                child("primaryLevel"),
                child("secondaryLevel"),
                child("alternativeLevel"),
                child("specialLevel"),
                child("pedagogicalLevel"),
                child("artisticLevel"),
                child("technologicalLevel"),
                child("cetproLevel"),
                child("addFilterSetButton"),
                clear_all_filters_button,
            )
            map_bottom = district_map.mapToItem(
                viewport,
                QPointF(0, district_map.property("height")),
            ).y()
            assert map_bottom <= viewport_height + 1, (
                map_bottom,
                viewport_height,
                scroll_view.property("contentHeight"),
            )
            for item in visible_controls:
                bottom = item.mapToItem(
                    viewport,
                    QPointF(0, item.property("height")),
                ).y()
                assert bottom <= scroll_view.property("contentHeight") + 1, (
                    item.objectName(),
                    bottom,
                    scroll_view.property("contentHeight"),
                )
    select_map_codes(district_webview, district_map, ("15", "13"))
    map_advance_button.click()
    application.processEvents()
    wait_for_map_count(district_map, expected_province_count)
    select_map_codes(district_webview, district_map, ("1501", "1301"))
    map_advance_button.click()
    application.processEvents()
    wait_for_map_count(district_map, expected_district_count)
    select_map_codes(district_webview, district_map, ("150101", "130112"))
    assert qml_value(district_map, "selectedCodes") == ["150101", "130112"]
    child("publicManagement").setProperty("checked", True)
    assert child("initialLevel")
    assert child("publicConventionManagement")
    assert child("alternativeLevel")
    assert child("specialLevel")
    assert child("pedagogicalLevel")
    assert child("artisticLevel")
    assert child("technologicalLevel")
    child("primaryLevel").setProperty("checked", True)
    child("cetproLevel").setProperty("checked", True)
    assert add_filter_button_label.property("color").name() == "#ffffff"
    assert QMetaObject.invokeMethod(window, "addFilterSet")
    assert filter_sets.property("count") == 2
    window.resize(560, 600)
    application.processEvents()
    subtitle = child("brandSubtitle")
    assert (
        subtitle.mapToItem(dashboard_header, QPointF(subtitle.width(), 0)).x()
        <= logs_button.mapToItem(dashboard_header, QPointF(0, 0)).x()
    )
    assert (
        logs_button.mapToItem(dashboard_header, QPointF(logs_button.width(), 0)).x()
        <= theme_selector.mapToItem(dashboard_header, QPointF(0, 0)).x()
    )
    assert (
        action_bar.mapToItem(window.contentItem(), QPointF(0, action_bar.height())).y()
        <= window.height() + 1
    )


if __name__ == "__main__":
    try:
        run()
    finally:
        view_model.shutdown()
