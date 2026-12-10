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
    bridge.setSelectionFromWeb("district", json.dumps(["invalid"]))
    assert "código desconocido" in child("districtMap").property("loadingError")
