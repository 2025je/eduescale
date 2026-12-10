from .qml_smoke_common import child, district_map, view_model, wait_for_web_condition


def run(qtbot):
    assert view_model.dataSource == "offline"
    assert child("offlineModeLabel").property("visible")
    assert not child("dataSourceCombo").property("enabled")
    assert not child("updateOfflineDatabaseButton").property("enabled")
    qtbot.waitUntil(lambda: district_map.property("mapReady"), timeout=35000)
    assert district_map.property("offlineMode")
    assert not district_map.property("mapStyleSelector").property("enabled")
    assert (
        district_map.property("mapStyleSelector").property("displayText")
        == "Sin mapa base"
    )
    wait_for_web_condition(
        qtbot,
        child("districtMapWebView"),
        district_map,
        "location.search === '?offline=1' && map.getStyle().layers.some(layer => layer.id === 'background')",
        "El mapa no inició con el estilo local",
    )
