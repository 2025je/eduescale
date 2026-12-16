from pathlib import Path

from PySide6.QtCore import Q_ARG, QMetaObject, QObject, QPointF

from .qml_smoke_common import (
    WorkflowStep,
    child,
    download_runner,
    live_schools_map,
    qml_value,
    settings,
    view_model,
    wait_for_frame,
    wait_for_web_condition,
    window,
)


def run(qtbot):
    def find_item(item, name):
        if item.objectName() == name:
            return item
        for nested in item.childItems():
            found = find_item(nested, name)
            if found:
                return found
        return None

    assert window.property("workflowStep") == WorkflowStep.BASE_DISTRICT
    assert "Paso 1 de 4" in child("schoolWizardTitle").property("text")
    continue_button = child("continueFromBaseDistrictButton")
    assert continue_button.property("visible")
    assert not continue_button.property("enabled")
    assert continue_button.property("text") == "Siguiente"
    page = child("schoolWizardPage")
    map_area = child("liveMapArea")

    def assert_continue_position(width, height, scale):
        window.resize(width, height)
        window.setProperty("textScale", scale)
        wait_for_frame(qtbot)
        button_top = continue_button.mapToItem(page, QPointF(0, 0)).y()
        button_bottom = continue_button.mapToItem(
            page, QPointF(0, continue_button.height())
        ).y()
        map_bottom = map_area.mapToItem(page, QPointF(0, map_area.height())).y()
        assert map_bottom <= button_top
        assert 0 <= page.height() - button_bottom <= 20, (
            width,
            height,
            scale,
            page.height(),
            button_bottom,
            map_area.height(),
        )
        assert map_area.height() > 0

    for width, height, scale in ((560, 600, 1.0), (560, 600, 1.5), (1280, 720, 1.0)):
        assert_continue_position(width, height, scale)
    window.setProperty("textScale", 1.0)
    webview = child("liveSchoolsMapWebView")
    qtbot.waitUntil(lambda: live_schools_map.property("mapReady"), timeout=35000)
    layers_section = live_schools_map.findChild(QObject, "mapControlLayersSection")
    layers_section.setProperty("expanded", True)
    qtbot.waitUntil(
        lambda: live_schools_map.findChild(QObject, "layersTree") is not None
    )
    layers_tree = live_schools_map.findChild(QObject, "layersTree")

    def find_layer(item):
        if (
            item.objectName() == "layerTreeEntry"
            and item.property("nodeKind") == "layer"
        ):
            return item
        for nested in item.childItems():
            found = find_layer(nested)
            if found:
                return found
        return None

    qtbot.waitUntil(lambda: find_layer(layers_tree) is not None)
    layer_entry = find_layer(layers_tree)
    glyph = find_item(layer_entry, "layerGeometryGlyph")
    geometry = layer_entry.property("nodeGeometry")
    original_glyph = glyph.property("text")
    assert original_glyph
    layer_entry.setProperty("nodeGeometry", "")
    assert glyph.property("text") == ""
    for geometry_value, expected in (
        ("point", "●"),
        ("line", "╱"),
        ("polygon", "▰"),
        ("raster", "▦"),
        ("group", "?"),
        ("unknown", "?"),
    ):
        layer_entry.setProperty("nodeGeometry", geometry_value)
        assert glyph.property("text") == expected
    layer_entry.setProperty("nodeGeometry", geometry)
    assert glyph.property("text") == original_glyph
    assert QMetaObject.invokeMethod(
        webview,
        "runJavaScript",
        Q_ARG(str, "window.mapTestScripts.showLimaForBaseDistrict()"),
    )
    wait_for_web_condition(
        qtbot,
        webview,
        live_schools_map,
        "window.mapTestScripts.hasLimaDistrictOutline()",
        "Deben mostrarse los límites distritales",
    )
    child("liveMapMaximizeButton").click()
    qtbot.waitUntil(lambda: live_schools_map.property("maximized"))
    fullscreen_continue = live_schools_map.findChild(
        QObject, "fullscreenContinueFromBaseDistrictButton"
    )
    assert fullscreen_continue.property("visible")
    assert not fullscreen_continue.property("enabled")
    surface = live_schools_map.property("mapSurfaceItem")
    navigation = live_schools_map.findChild(QObject, "mapNavigationControls")
    status_bar = live_schools_map.findChild(QObject, "mapStatusBar")
    for width, height, scale in ((560, 600, 1.5), (1280, 720, 1.0)):
        window.resize(width, height)
        window.setProperty("textScale", scale)
        wait_for_frame(qtbot)
        assert (
            abs(
                surface.height()
                - fullscreen_continue.y()
                - fullscreen_continue.height()
                - 36
            )
            <= 1
        )
        assert navigation.y() + navigation.height() <= fullscreen_continue.y()
        assert status_bar.x() + status_bar.width() <= fullscreen_continue.x()
        assert fullscreen_continue.x() >= 0
        assert fullscreen_continue.x() + fullscreen_continue.width() <= surface.width()
    window.setProperty("textScale", 1.0)
    child("fullscreenBaseDistrictButton").click()
    qtbot.waitUntil(lambda: live_schools_map.property("waitingForTravelOrigin"))
    assert not continue_button.property("enabled")
    wait_for_web_condition(
        qtbot,
        webview,
        live_schools_map,
        "window.mapTestScripts.baseDistrictPickActive()",
        "Debe activarse la elección del distrito base",
    )
    assert QMetaObject.invokeMethod(
        webview,
        "runJavaScript",
        Q_ARG(str, "window.mapTestScripts.clickLimaForBaseDistrict()"),
    )
    qtbot.waitUntil(lambda: continue_button.property("enabled"), timeout=15000)
    qtbot.waitUntil(lambda: fullscreen_continue.property("enabled"))
    assert "LIMA" in live_schools_map.property("travelOriginDistrict").upper()
    assert "Siguiente" in child("baseDistrictStatus").property("text")
    assert window.property("workflowStep") == WorkflowStep.BASE_DISTRICT
    origin = (
        live_schools_map.property("travelLatitude"),
        live_schools_map.property("travelLongitude"),
        live_schools_map.property("travelOriginCriterion"),
    )
    dialog = child("travelDistrictSuggestionsDialog")
    assert not dialog.property("visible")
    fullscreen_continue.click()
    qtbot.waitUntil(lambda: not live_schools_map.property("maximized"))
    assert window.property("workflowStep") == WorkflowStep.SUGGESTIONS
    assert "Paso 2 de 4" in child("schoolWizardTitle").property("text")
    qtbot.waitUntil(lambda: dialog.property("visible"), timeout=30000)
    model = window.property("travelDistrictSuggestionModel")
    assert model.property("count") > 0
    for index in range(20):
        row = dict(model.get(0))
        row["code"] = f"test-{index}"
        row["selected"] = False
        model.append(row)
    suggestion_list = child("travelDistrictSuggestionList")
    suggestion_scrollbar = child("travelDistrictSuggestionScrollBar")
    qtbot.waitUntil(
        lambda: (
            suggestion_list.property("contentHeight")
            > suggestion_list.property("height")
            and suggestion_scrollbar.property("visible")
            and find_item(suggestion_list, "travelDistrictSuggestionDelegate")
            is not None
        )
    )
    suggestion_delegate = find_item(suggestion_list, "travelDistrictSuggestionDelegate")
    assert suggestion_delegate.property("width") + suggestion_scrollbar.property(
        "width"
    ) <= suggestion_list.property("width")
    child("applyTravelDistrictSuggestionsButton").click()
    qtbot.waitUntil(lambda: window.property("workflowStep") == WorkflowStep.FILTERS)
    assert qml_value(window, "selectedDistrictCodes")
    assert not child("districtMap").property("visible")
    assert child("selectedDistrictList").property("visible")
    assert "Paso 3 de 4" in child("filtersStepTitle").property("text")
    selected_count = len(qml_value(window, "selectedDistrictCodes"))
    district_list = child("selectedDistrictList")

    qtbot.waitUntil(
        lambda: find_item(district_list, "removeSuggestedDistrictButton") is not None
    )
    find_item(district_list, "removeSuggestedDistrictButton").click()
    qtbot.waitUntil(
        lambda: len(qml_value(window, "selectedDistrictCodes")) == selected_count - 1
    )
    selected_codes = qml_value(window, "selectedDistrictCodes")
    district_codes = qml_value(view_model, "districtCodes")[:30]
    assert len(district_codes) >= 20
    assert QMetaObject.invokeMethod(
        window,
        "updateMapSelection",
        Q_ARG("QVariant", "district"),
        Q_ARG("QVariant", district_codes),
    )
    assert len(qml_value(window, "selectedDistrictCodes")) == len(district_codes)
    district_scrollbar = child("selectedDistrictScrollBar")
    qtbot.waitUntil(
        lambda: (
            district_list.property("contentHeight") > district_list.property("height")
            and district_scrollbar.property("visible")
            and find_item(district_list, "selectedDistrictDelegate") is not None
        )
    )
    district_delegate = find_item(district_list, "selectedDistrictDelegate")
    assert district_delegate.property("width") + district_scrollbar.property(
        "width"
    ) <= district_list.property("width")
    assert QMetaObject.invokeMethod(
        window,
        "updateMapSelection",
        Q_ARG("QVariant", "district"),
        Q_ARG("QVariant", selected_codes),
    )
    assert live_schools_map.property("travelLatitude") == origin[0]
    assert live_schools_map.property("travelLongitude") == origin[1]
    assert live_schools_map.property("travelOriginCriterion") == origin[2]
    child("publicManagement").setProperty("checked", True)
    child("primaryLevel").setProperty("checked", True)
    child("addFilterSetButton").click()
    child("scrapeButton").click()
    qtbot.waitUntil(lambda: window.property("workflowStep") == WorkflowStep.REVIEW)
    with qtbot.waitSignal(download_runner.started, timeout=5000):
        child("startSearchButton").click()
    assert window.property("workflowStep") == WorkflowStep.SEARCHING
    with qtbot.waitSignal(view_model.schoolSearchCompleted, timeout=5000):
        download_runner.completed.emit(
            str(Path(settings.fileName()).parent / "schools.sqlite3"), 1, 1, 1
        )
    assert window.property("workflowStep") == WorkflowStep.RESULTS
    assert "Paso 4 de 4" in child("schoolWizardTitle").property("text")
    window.setProperty("pendingAction", "excel")
    assert QMetaObject.invokeMethod(window, "openPendingConfirmation")
    confirmation = child("exportConfirmationDialog")
    qtbot.waitUntil(lambda: confirmation.property("visible"))
    assert confirmation.property("originLabel") == live_schools_map.property(
        "travelOriginDistrict"
    )
    child("cancelConfirmationButton").click()
    child("schoolWizardCloseButton").click()
    qtbot.waitUntil(lambda: window.property("workflowStep") == WorkflowStep.FILTERS)
    child("backToBaseDistrictButton").click()
    qtbot.waitUntil(lambda: window.property("workflowStep") == WorkflowStep.SUGGESTIONS)
    child("backToDistrictBaseButton").click()
    qtbot.waitUntil(
        lambda: window.property("workflowStep") == WorkflowStep.BASE_DISTRICT
    )
    assert continue_button.property("enabled")
    assert_continue_position(560, 600, 1.5)
    continue_button.click()
    assert window.property("workflowStep") == WorkflowStep.SUGGESTIONS
    assert window.findChild(type(webview), "liveSchoolsMapWebView") == webview
