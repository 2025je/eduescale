import json
import time

from .qml_smoke_common import child, qml_load_seconds, qml_value, view_model, window


def run(qtbot):
    codes = view_model.districtCodes
    expected = codes + [codes[0]]
    assert qml_load_seconds < 10, f"QML startup took {qml_load_seconds:.2f} seconds"
    assert qml_value(window, "selectedDistrictCodes") == expected

    bridge = child("mapBridge")
    start = time.perf_counter()
    bridge.setSelectionFromWeb("district", json.dumps(codes))
    assert time.perf_counter() - start < 10
    assert qml_value(window, "selectedDistrictCodes") == codes
    status_bar = child("mapStatusBar")
    assert not status_bar.property("visible")
    bridge.reportCursor(-77.03, -12.04, "Lima · Lima", "Colegio X")
    assert status_bar.property("visible")
    assert "-12.04000, -77.03000" in child("mapStatusText").property("text")
    assert "Colegio: Colegio X" in child("mapStatusText").property("text")
    bridge.clearCursor()
    assert not status_bar.property("visible")
    bridge.reportZoom(9.26)
    assert status_bar.property("visible")
    assert "Zoom 9.3" in child("mapStatusText").property("text")
    bridge.reportBearing(90)
    assert child("mapCompassNeedle").property("rotation") == -90
    assert child("zoomInButton") is not None and child("rotateLeftButton") is not None
    assert child("measureButton") is not None
    assert not child("mapMeasurePanel").property("visible")
    bridge.reportMeasure(1500, 2)
    district_map = child("districtMap")
    assert district_map.property("measurePoints") == 2
    assert district_map.property("measureMeters") == 1500
    bridge.setSelectionFromWeb("district", json.dumps(["invalid"]))
    assert "código desconocido" in child("districtMap").property("loadingError")
