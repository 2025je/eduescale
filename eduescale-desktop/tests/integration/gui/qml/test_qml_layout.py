import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.qt_test_environment import WEBENGINE_CACHE_ERRORS


@pytest.mark.parametrize(
    "scenario",
    (
        "startup",
        "end_to_end",
        "logs",
        "layout",
        "search",
        "offline_controls",
        "offline_map",
        "offline_launch",
    ),
)
def test_main_qml_scenarios(tmp_path, scenario):
    run_scenario(tmp_path, scenario)


@pytest.mark.parametrize("school_count", (50_000, 100_000))
def test_offline_map_large_database(tmp_path, school_count):
    run_scenario(tmp_path, "offline_map_scale", str(school_count))


def run_scenario(tmp_path, scenario, phase=None):
    environment = os.environ.copy()
    environment.setdefault("QT_QPA_PLATFORM", "offscreen")
    environment.setdefault(
        "QTWEBENGINE_CHROMIUM_FLAGS",
        "--use-gl=angle --use-angle=swiftshader --enable-webgl "
        "--enable-unsafe-swiftshader",
    )
    environment["EDUESCALE_QML_SCENARIO"] = scenario
    environment["EDUESCALE_QML_SETTINGS"] = str(tmp_path / "settings.ini")
    if phase is not None:
        environment["EDUESCALE_QML_STATE_PHASE"] = phase
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(Path(__file__).with_name("_pytest_qml_scenario.py")),
            "-q",
            "-s",
        ],
        capture_output=True,
        check=False,
        env=environment,
        encoding="utf-8",
        errors="replace",
        timeout=90,
    )

    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
    for error in WEBENGINE_CACHE_ERRORS:
        assert error not in result.stdout + result.stderr, (
            f"{result.stdout}\n{result.stderr}"
        )
    assert 'Binding loop detected for property "height"' not in result.stderr
    assert 'Binding loop detected for property "contentHeight"' not in result.stderr
    assert "Could not convert argument" not in result.stderr
    assert (
        "Cannot anchor to an item that isn't a parent or sibling" not in result.stderr
    )
    assert 'unknown property "updateable"' not in result.stderr
    assert 'source "schools-live" not found' not in result.stderr
    assert "Cannot read property 'exportsAvailable' of null" not in result.stderr
    assert "operationRunning' of null" not in result.stderr
    assert "exportHistory' of null" not in result.stderr
    assert "roadGraph' of null" not in result.stderr
    assert "Cannot set " not in result.stderr
    assert "QML WebEngineProfile: Please use WebEngineProfilePrototype" not in (
        result.stderr
    )


def test_state_is_restored_after_restart(tmp_path):
    run_scenario(tmp_path, "state", "write")
    import json

    from PySide6.QtCore import QSettings

    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    state = json.loads(settings.value("uiState/selectionMap"))
    assert state["camera"]["zoom"] == 5
    run_scenario(tmp_path, "state", "restore")


def test_restoring_many_districts_does_not_block_startup(tmp_path):
    from PySide6.QtCore import QSettings

    assets = Path(__file__).parents[4] / "eduescale" / "gui" / "assets"
    districts = json.loads((assets / "districts_map.json").read_bytes())["features"]
    codes = sorted(feature["properties"]["ubigeo"] for feature in districts)
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue(
        "uiState/search", json.dumps({"districts": codes + ["invalid", codes[0]]})
    )
    settings.sync()
    run_scenario(tmp_path, "many_districts")


def test_webengine_profile_storage_is_unique_per_process():
    script = """
import json
import sys
sys.path.insert(0, sys.argv[1])
from tests.qt_test_environment import isolate_qt_test_storage
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtWebEngineQuick import QtWebEngineQuick
from PySide6.QtWidgets import QApplication

isolate_qt_test_storage()
QtWebEngineQuick.initialize()
app = QApplication([])
profile = QWebEngineProfile("eduescale-map")
print(json.dumps([profile.cachePath(), profile.persistentStoragePath()]))
"""
    tests_directory = Path(__file__).resolve().parents[4]
    paths = []
    for _ in range(2):
        result = subprocess.run(
            [sys.executable, "-c", script, str(tests_directory)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=True,
        )
        paths.append(json.loads(result.stdout))
    assert paths[0][0] != paths[1][0]
    assert paths[0][1] != paths[1][1]
