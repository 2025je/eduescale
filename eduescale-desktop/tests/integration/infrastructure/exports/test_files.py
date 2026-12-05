import os

import pytest

from eduescale.infrastructure.exports import files


def test_failed_second_publication_restores_previous_data(tmp_path, mocker):
    excel = tmp_path / "schools.xlsx"
    data = tmp_path / "schools.eduescale"
    temporary_excel = tmp_path / "new.xlsx"
    temporary_data = tmp_path / "new.eduescale"
    excel.write_bytes(b"old excel")
    data.write_bytes(b"old data")
    temporary_excel.write_bytes(b"new excel")
    temporary_data.write_bytes(b"new data")
    replace = os.replace

    def fail_excel(source, target):
        if source == temporary_excel:
            raise OSError("excel locked")
        replace(source, target)

    mocker.patch.object(files.os, "replace", side_effect=fail_excel)
    with pytest.raises(OSError, match="excel locked"):
        files.replace_export_pair(temporary_excel, excel, temporary_data, data)

    assert excel.read_bytes() == b"old excel"
    assert data.read_bytes() == b"old data"
    assert not list(tmp_path.glob(".eduescale-backup-*"))


def test_failed_rollback_preserves_backup_and_reports_its_path(tmp_path, mocker):
    excel = tmp_path / "schools.xlsx"
    data = tmp_path / "schools.eduescale"
    temporary_excel = tmp_path / "new.xlsx"
    temporary_data = tmp_path / "new.eduescale"
    excel.write_bytes(b"old excel")
    data.write_bytes(b"old data")
    temporary_excel.write_bytes(b"new excel")
    temporary_data.write_bytes(b"new data")
    replace = os.replace

    def fail_publication_and_restore(source, target):
        if source == temporary_excel:
            raise OSError("excel locked")
        if source.name.startswith(".eduescale-backup-"):
            raise OSError("restore locked")
        replace(source, target)

    mocker.patch.object(files.os, "replace", side_effect=fail_publication_and_restore)
    with pytest.raises(OSError, match="excel locked") as error:
        files.replace_export_pair(temporary_excel, excel, temporary_data, data)

    backups = list(tmp_path.glob(".eduescale-backup-*"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"old data"
    assert str(backups[0]) in str(error.value)
    assert "restore locked" in str(error.value)
    assert excel.read_bytes() == b"old excel"


def test_failed_backup_cleanup_returns_warning_without_losing_exports(tmp_path, mocker):
    excel = tmp_path / "schools.xlsx"
    data = tmp_path / "schools.eduescale"
    temporary_excel = tmp_path / "new.xlsx"
    temporary_data = tmp_path / "new.eduescale"
    excel.write_bytes(b"old excel")
    data.write_bytes(b"old data")
    temporary_excel.write_bytes(b"new excel")
    temporary_data.write_bytes(b"new data")
    unlink = type(data).unlink

    def fail_backup_cleanup(path, *args, **kwargs):
        if path.name.startswith(".eduescale-backup-"):
            raise OSError("cleanup locked")
        return unlink(path, *args, **kwargs)

    mocker.patch.object(
        type(data), "unlink", autospec=True, side_effect=fail_backup_cleanup
    )
    warning = files.replace_export_pair(temporary_excel, excel, temporary_data, data)

    assert "cleanup locked" in warning
    assert excel.read_bytes() == b"new excel"
    assert data.read_bytes() == b"new data"
    backups = list(tmp_path.glob(".eduescale-backup-*"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"old data"
