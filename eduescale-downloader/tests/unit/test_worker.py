import sys
from pathlib import Path

import pytest
from eduescale_contracts.events import EVENT_MARKER, FailedEvent, decode_event
from eduescale_contracts.schools import SchoolFilters

from eduescale_downloader import worker as download_worker


def test_worker_parses_filters_and_runs_fetcher(tmp_path, monkeypatch, mocker):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "eduescale-downloader",
            "--output",
            str(tmp_path / "schools.eduescale-snapshot"),
            "--filters-json",
            '[{"region_code":"01","level":["primaria"]}]',
            "--checkpoint-dir",
            str(tmp_path / "checkpoint"),
            "--checkpoint-fingerprint",
            "fingerprint",
        ],
    )
    fetcher = mocker.patch.object(download_worker, "SchoolFetcher")

    download_worker.main()

    fetcher.assert_called_once_with(
        tmp_path / "schools.eduescale-snapshot",
        [SchoolFilters(region_code="01", level=("primaria",))],
        checkpoint_dir=Path(tmp_path / "checkpoint"),
        checkpoint_fingerprint="fingerprint",
    )
    fetcher.return_value.run.assert_called_once_with()


def test_worker_uses_utf8_for_frozen_location_responses(monkeypatch, mocker):
    stdout = mocker.Mock()
    stderr = mocker.Mock()
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)
    monkeypatch.setattr(sys, "argv", ["eduescale-downloader", "--locations", "regions"])
    mocker.patch.object(
        download_worker, "fetch_regions", return_value=[("01", "Áncash")]
    )

    download_worker.main()

    stdout.reconfigure.assert_called_once_with(
        encoding="utf-8", errors="backslashreplace"
    )
    stderr.reconfigure.assert_called_once_with(
        encoding="utf-8", errors="backslashreplace"
    )
    stdout.write.assert_any_call('[["01","Áncash"]]')


@pytest.mark.parametrize("filename", ["schools.ndjson", "schools", "schools.eduescale"])
def test_worker_rejects_other_output_extensions(
    tmp_path, monkeypatch, capsys, filename
):
    monkeypatch.setattr(
        sys, "argv", ["eduescale-downloader", "--output", str(tmp_path / filename)]
    )

    with pytest.raises(SystemExit) as error:
        download_worker.main()

    assert error.value.code == 2
    assert ".eduescale-snapshot" in capsys.readouterr().err


def test_worker_accepts_uppercase_output_extension(tmp_path, monkeypatch, mocker):
    path = tmp_path / "schools.EDUESCALE-SNAPSHOT"
    monkeypatch.setattr(sys, "argv", ["eduescale-downloader", "--output", str(path)])
    fetcher = mocker.patch.object(download_worker, "SchoolFetcher")

    download_worker.main()

    assert fetcher.call_args.args[0] == path
    fetcher.return_value.run.assert_called_once_with()


def test_worker_emits_failed_terminal_event(tmp_path, monkeypatch, mocker, caplog):
    monkeypatch.setattr(
        sys,
        "argv",
        ["eduescale-downloader", "--output", str(tmp_path / "data.eduescale-snapshot")],
    )
    mocker.patch.object(
        download_worker, "SchoolFetcher"
    ).return_value.run.side_effect = ValueError("ESCALE no disponible")
    with pytest.raises(ValueError, match="ESCALE no disponible"):
        download_worker.main()
    messages = [
        record.message for record in caplog.records if EVENT_MARKER in record.message
    ]
    assert len(messages) == 1
    assert decode_event(messages[0].split(EVENT_MARKER, 1)[1]) == FailedEvent(
        message="ESCALE no disponible"
    )
