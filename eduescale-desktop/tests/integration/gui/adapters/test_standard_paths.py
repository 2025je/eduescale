import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings, QStandardPaths

from eduescale.gui.adapters import standard_paths
from eduescale.gui.adapters.standard_paths import (
    MIGRATION_MARKER,
    migrate_legacy_data,
)
from eduescale.infrastructure.persistence.checkpoints import checkpoint_id_for_path


def test_migration_preserves_data_and_remaps_database_and_checkpoint(tmp_path):
    legacy = tmp_path / "old"
    data = tmp_path / "new"
    cache = tmp_path / "cache"
    legacy.mkdir()
    (legacy / "basemap").mkdir()
    (legacy / "basemap" / "map.pmtiles").write_bytes(b"map")
    (cache / "webengine").mkdir(parents=True)
    (cache / "webengine" / "existing").write_bytes(b"existing")
    database = legacy / "escale.sqlite3"
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("data/offlineDatabasePath", str(database))
    checkpoint = legacy / "download-checkpoints" / checkpoint_id_for_path(database)
    checkpoint.mkdir(parents=True)
    (checkpoint / "manifest.json").write_text("checkpoint", encoding="utf-8")

    with closing(sqlite3.connect(database)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE schools(name TEXT)")
        db.execute("INSERT INTO schools VALUES ('Colegio')")
        db.commit()
        migrate_legacy_data(legacy, data, cache, settings)

    with closing(sqlite3.connect(data / database.name)) as migrated, migrated:
        assert migrated.execute("SELECT name FROM schools").fetchone() == ("Colegio",)
    assert database.exists()
    assert (legacy / "basemap" / "map.pmtiles").read_bytes() == b"map"
    assert (cache / "basemap" / "map.pmtiles").read_bytes() == b"map"
    assert (cache / "webengine" / "existing").read_bytes() == b"existing"
    assert settings.value("data/offlineDatabasePath") == str(data / database.name)
    assert (
        data
        / "download-checkpoints"
        / checkpoint_id_for_path(data / database.name)
        / "manifest.json"
    ).read_text(encoding="utf-8") == "checkpoint"
    assert (data / MIGRATION_MARKER).is_file()
    migrate_legacy_data(legacy, data, cache, settings)


def test_migration_does_not_overwrite_conflicting_files(tmp_path):
    legacy = tmp_path / "old"
    data = tmp_path / "new"
    cache = tmp_path / "cache"
    legacy.mkdir()
    data.mkdir()
    (legacy / "item").write_bytes(b"old")
    (data / "item").write_bytes(b"new")
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)

    with pytest.raises(FileExistsError):
        migrate_legacy_data(legacy, data, cache, settings)

    assert (legacy / "item").read_bytes() == b"old"
    assert (data / "item").read_bytes() == b"new"
    assert not (data / MIGRATION_MARKER).exists()


def test_migration_recovers_after_marker_failure_and_remaps_other_databases(
    tmp_path, monkeypatch
):
    legacy = tmp_path / "old"
    data = tmp_path / "new"
    cache = tmp_path / "cache"
    legacy.mkdir()
    selected = legacy / "selected.sqlite3"
    other = legacy / "other.sqlite3"
    for database in (selected, other):
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("CREATE TABLE schools(name TEXT)")
        checkpoint = legacy / "download-checkpoints" / checkpoint_id_for_path(database)
        checkpoint.mkdir(parents=True)
        (checkpoint / "manifest.json").write_text(database.name, encoding="utf-8")
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("data/offlineDatabasePath", str(selected))
    touch = Path.touch

    def fail_marker(path, *args, **kwargs):
        if path.name == MIGRATION_MARKER:
            raise OSError("marker failure")
        return touch(path, *args, **kwargs)

    with monkeypatch.context() as context:
        context.setattr(Path, "touch", fail_marker)
        with pytest.raises(OSError, match="marker failure"):
            migrate_legacy_data(legacy, data, cache, settings)

    assert settings.value("data/offlineDatabasePath") == str(data / selected.name)
    migrate_legacy_data(legacy, data, cache, settings)
    for database in (selected, other):
        checkpoint = (
            data / "download-checkpoints" / checkpoint_id_for_path(data / database.name)
        )
        assert (checkpoint / "manifest.json").read_text(
            encoding="utf-8"
        ) == database.name
    assert (data / MIGRATION_MARKER).is_file()


@pytest.mark.parametrize("destination", ["same", "child", "parent", "cache-child"])
def test_migration_rejects_overlapping_directories(tmp_path, destination):
    legacy = tmp_path / "old"
    legacy.mkdir()
    data = tmp_path / "data"
    cache = tmp_path / "cache"
    if destination == "same":
        data = legacy
    elif destination == "child":
        data = legacy / "nested"
    elif destination == "parent":
        data = tmp_path
    else:
        cache = legacy / "cache"
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)

    with pytest.raises(OSError, match="destino coincide"):
        migrate_legacy_data(legacy, data, cache, settings)
    assert not (legacy / MIGRATION_MARKER).exists()


def test_prepare_standard_paths_migrates_to_qt_directories(tmp_path, mocker):
    data, cache, legacy = (tmp_path / name for name in ("data", "cache", "old"))
    legacy.mkdir()
    (legacy / "saved.txt").write_text("saved", encoding="utf-8")
    locations = {
        QStandardPaths.StandardLocation.AppLocalDataLocation: str(data),
        QStandardPaths.StandardLocation.CacheLocation: str(cache),
    }
    mocker.patch.object(
        standard_paths.QStandardPaths,
        "writableLocation",
        side_effect=lambda location: locations[location],
    )
    mocker.patch.object(standard_paths, "legacy_data_directory", return_value=legacy)
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)

    assert standard_paths.prepare_standard_paths(settings) == (data, cache)
    assert (data / "saved.txt").read_text(encoding="utf-8") == "saved"
    assert (data / MIGRATION_MARKER).exists()


def test_prepare_standard_paths_reports_missing_qt_location(mocker):
    mocker.patch.object(
        standard_paths.QStandardPaths, "writableLocation", return_value=""
    )
    with pytest.raises(OSError, match="Qt no proporcionó"):
        standard_paths.prepare_standard_paths(None)


def test_migration_preserves_external_selected_database_setting(tmp_path):
    legacy, data, cache = (tmp_path / name for name in ("old", "data", "cache"))
    legacy.mkdir()
    external = tmp_path / "external.sqlite3"
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("data/offlineDatabasePath", str(external))
    migrate_legacy_data(legacy, data, cache, settings)
    assert settings.value("data/offlineDatabasePath") == str(external)
