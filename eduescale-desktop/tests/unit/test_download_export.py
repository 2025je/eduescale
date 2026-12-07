import sys

import pytest
from eduescale_contracts.schools import SchoolFilters

from eduescale import download_export


def test_export_uses_snapshot_extension(tmp_path, monkeypatch, mocker):
    output = tmp_path / "schools.xlsx"
    checkpoint = tmp_path / "checkpoint"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "eduescale-download-export",
            "--output",
            str(output),
            "--region-code",
            "22",
            "--checkpoint-dir",
            str(checkpoint),
            "--checkpoint-fingerprint",
            "fingerprint",
        ],
    )
    download = mocker.patch.object(download_export, "download_snapshot")
    importer = mocker.patch.object(download_export, "import_snapshot")

    download_export.main()

    snapshot = download.call_args.args[0]
    assert snapshot.name == "colegios.eduescale-snapshot"
    download.assert_called_once_with(
        snapshot,
        [SchoolFilters(region_code="22")],
        checkpoint_dir=checkpoint,
        checkpoint_fingerprint="fingerprint",
    )
    assert importer.call_args.args[:2] == (snapshot, output)


def test_export_rejects_non_output_operation(monkeypatch, capsys):
    monkeypatch.setattr(
        sys, "argv", ["eduescale-download-export", "--locations", "regions"]
    )

    with pytest.raises(SystemExit) as error:
        download_export.main()

    assert error.value.code == 2
    assert "Se requiere --output" in capsys.readouterr().err
