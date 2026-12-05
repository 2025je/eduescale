import json

import pytest
from PySide6.QtCore import QCoreApplication, QSettings

from eduescale.gui.services.export_history import (
    ExportHistory,
    QSettingsExportHistoryStore,
)


@pytest.fixture
def settings(tmp_path):
    application = QCoreApplication.instance() or QCoreApplication([])
    result = QSettings(
        str(tmp_path / "settings.ini"),
        QSettings.Format.IniFormat,
    )
    yield result
    assert application is not None


def test_export_history_store_round_trips_entries(settings):
    store = QSettingsExportHistoryStore(settings)
    entries = [
        {
            "timestamp": "2026-01-01T10:00:00+00:00",
            "format": "Excel",
            "file": "schools.xlsx",
            "status": "Completada",
            "filters": "Lima · primaria",
        }
    ]

    assert store.load() == ([], None)
    assert store.save(entries)
    assert store.load() == (entries, None)


def test_export_history_retains_entry_and_warns_when_save_fails(mocker):
    store = mocker.Mock()
    store.load.return_value = ([], "invalid_json")
    store.save.return_value = False
    history = ExportHistory(store)

    assert history.warning == "El historial guardado está dañado."
    assert not history.record("excel", "schools.xlsx", "Fallida", "Lima")
    assert history.warning == "No se pudo guardar el historial."
    assert history.entries[0]["filters"] == "Lima"
    store.save.assert_called_once_with(history.entries)


@pytest.mark.parametrize(
    ("value", "expected_error"),
    [
        (["not", "json"], "unexpected_value_type"),
        ("{", "invalid_json"),
        ("{}", "not_a_list"),
        (json.dumps([{"file": "schools.xlsx"}]), "invalid_entry"),
    ],
)
def test_export_history_store_rejects_invalid_values(
    settings,
    value,
    expected_error,
):
    settings.setValue("export/history", value)
    entries, error = QSettingsExportHistoryStore(settings).load()

    assert entries == []
    assert error == expected_error
