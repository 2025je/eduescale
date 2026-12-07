import sys

from eduescale import download_export


def test_export_uses_snapshot_extension(tmp_path, monkeypatch, mocker):
    output = tmp_path / "schools.xlsx"
    monkeypatch.setattr(
        sys, "argv", ["eduescale-download-export", "--output", str(output)]
    )
    fetcher = mocker.patch.object(download_export, "SchoolFetcher")
    importer = mocker.patch.object(download_export, "import_snapshot")

    download_export.main()

    snapshot = fetcher.call_args.args[0]
    assert snapshot.name == "colegios.eduescale-snapshot"
    fetcher.return_value.run.assert_called_once_with()
    assert importer.call_args.args[:2] == (snapshot, output)
