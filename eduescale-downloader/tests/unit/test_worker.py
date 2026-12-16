import json
import sys
from pathlib import Path

import pytest
from eduescale_contracts.events import EVENT_MARKER, FailedEvent, decode_event
from eduescale_contracts.schools import SchoolFilters
from rich.text import Text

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
    download = mocker.patch.object(download_worker, "download_snapshot")

    download_worker.main()

    download.assert_called_once_with(
        tmp_path / "schools.eduescale-snapshot",
        [SchoolFilters(region_code="01", level=("primaria",))],
        checkpoint_dir=Path(tmp_path / "checkpoint"),
        checkpoint_fingerprint="fingerprint",
    )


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
    download = mocker.patch.object(download_worker, "download_snapshot")

    download_worker.main()

    assert download.call_args.args[0] == path


def test_worker_emits_failed_terminal_event(tmp_path, monkeypatch, mocker, caplog):
    monkeypatch.setattr(
        sys,
        "argv",
        ["eduescale-downloader", "--output", str(tmp_path / "data.eduescale-snapshot")],
    )
    mocker.patch.object(download_worker, "download_snapshot").side_effect = ValueError(
        "ESCALE no disponible"
    )
    with pytest.raises(ValueError, match="ESCALE no disponible"):
        download_worker.main()
    messages = [
        record.message for record in caplog.records if EVENT_MARKER in record.message
    ]
    assert len(messages) == 1
    assert decode_event(messages[0].split(EVENT_MARKER, 1)[1]) == FailedEvent(
        message="ESCALE no disponible"
    )


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["--output", "schools.eduescale-snapshot", "--locations", "regions"],
        ["--locations", "invalid"],
        ["--unknown"],
    ],
)
def test_worker_rejects_invalid_operations(arguments, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["eduescale-downloader", *arguments])

    with pytest.raises(SystemExit) as error:
        download_worker.main()

    captured = capsys.readouterr()
    assert error.value.code == 2
    assert captured.err
    assert not captured.out


@pytest.mark.parametrize(
    ("kind", "fetcher"),
    [
        ("regions", "fetch_regions"),
        ("provinces", "fetch_provinces"),
        ("districts", "fetch_districts"),
    ],
)
def test_worker_location_output_remains_json(
    kind, fetcher, monkeypatch, mocker, capsys
):
    monkeypatch.setattr(
        sys,
        "argv",
        ["eduescale-downloader", "--locations", kind, "--parent-code", "01"],
    )
    fetch = mocker.patch.object(
        download_worker, fetcher, return_value=[("01", "Áncash")]
    )

    download_worker.main()

    if kind == "regions":
        fetch.assert_called_once_with()
    else:
        fetch.assert_called_once_with("01")
    captured = capsys.readouterr()
    assert json.loads(captured.out) == [["01", "Áncash"]]
    assert not captured.err


def test_worker_completes_checkpoint(tmp_path, monkeypatch, mocker):
    checkpoint = tmp_path / "checkpoint"
    monkeypatch.setattr(
        sys, "argv", ["eduescale-downloader", "--complete-checkpoint", str(checkpoint)]
    )
    complete = mocker.patch.object(
        download_worker.DownloadCheckpoint, "mark_directory_complete"
    )

    download_worker.main()

    complete.assert_called_once_with(checkpoint)


@pytest.mark.parametrize("force_color", [False, True])
def test_worker_help_lists_existing_options(monkeypatch, capsys, force_color):
    if force_color:
        monkeypatch.setenv("FORCE_COLOR", "1")
        monkeypatch.setenv("TERM", "xterm")
    else:
        monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.setattr(sys, "argv", ["eduescale-downloader", "--help"])

    download_worker.main()

    help_text = Text.from_ansi(capsys.readouterr().out).plain
    for option in (
        "--output",
        "--locations",
        "--complete-checkpoint",
        "--parent-code",
        "--filters-json",
        "--region-code",
        "--province-code",
        "--district-code",
        "--management",
        "--level",
        "--checkpoint-dir",
        "--checkpoint-fingerprint",
    ):
        assert option in help_text
