import json

import pytest

from eduescale.gui.services.export_history import QSettingsExportHistoryStore
from eduescale.infrastructure.basemap.downloader import BasemapFiles
from eduescale.infrastructure.exports.eduescale_schema import school_record


class _Settings:
    def __init__(self, value):
        self._value = value

    def value(self, key, default):
        return self._value


ENTRY = {
    "timestamp": "2026-01-01T10:00:00-05:00",
    "format": ".eduescale",
    "file": "a.eduescale",
    "status": "ok",
    "filters": "",
}


@pytest.mark.parametrize(
    ("contents", "expected"),
    [
        ('{"max_zoom": 10}', 10),
        ('{"max_zoom": 3}', 0),
        ('{"max_zoom": 15}', 0),
        ('{"max_zoom": "diez"}', 0),
        ("{}", 0),
        ("no es json", 0),
    ],
)
def test_basemap_manifest_validates_max_zoom(tmp_path, contents, expected):
    (tmp_path / "basemap.json").write_text(contents, encoding="utf-8")

    assert BasemapFiles(tmp_path).max_zoom() == expected


def test_basemap_manifest_missing_file_means_no_offline_map(tmp_path):
    assert BasemapFiles(tmp_path).max_zoom() == 0


def test_export_history_accepts_well_formed_entries():
    store = QSettingsExportHistoryStore(_Settings(json.dumps([ENTRY])))

    assert store.load() == ([ENTRY], None)


@pytest.mark.parametrize(
    "entry",
    [
        {**ENTRY, "extra": "x"},
        {key: value for key, value in ENTRY.items() if key != "status"},
        {**ENTRY, "status": 1},
        "texto",
    ],
)
def test_export_history_rejects_malformed_entries(entry):
    store = QSettingsExportHistoryStore(_Settings(json.dumps([ENTRY, entry])))

    assert store.load() == ([], "invalid_entry")


def test_school_record_keeps_android_fields_and_optional_management():
    item = {"nombre": "Colegio", "longitud": -73.2, "ignorado": 1}

    record = school_record("Loreto", "Maynas", "Iquitos", item)

    assert record["departamento"] == "Loreto"
    assert record["nombre"] == "Colegio"
    assert record["direccion"] is None
    assert "ignorado" not in record
    assert "gestion_dependencia" not in record
    item["gestion_dependencia"] = "A4"
    assert school_record("L", "M", "I", item)["gestion_dependencia"] == "A4"
