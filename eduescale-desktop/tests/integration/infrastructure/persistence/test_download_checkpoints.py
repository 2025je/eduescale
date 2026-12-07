from eduescale_contracts.schools import SchoolFilters
from eduescale_downloader.infrastructure.persistence.checkpoints import (
    DownloadCheckpoint,
)

from eduescale.infrastructure.persistence import checkpoints
from eduescale.infrastructure.persistence.checkpoints import DownloadCheckpointGateway


def test_checkpoint_reuses_valid_pages_and_invalidates_completed_downloads(tmp_path):
    checkpoint = DownloadCheckpoint(tmp_path, "same-search")
    checkpoint.set_filter_totals([51])
    checkpoint.save_page(0, 0, b"<page>first</page>")

    resumed_checkpoint = DownloadCheckpoint(tmp_path, "same-search")
    assert resumed_checkpoint.cached_page_count == 1
    assert resumed_checkpoint.load_page(0, 0) == b"<page>first</page>"

    DownloadCheckpoint.mark_directory_complete(tmp_path)
    completed_checkpoint = DownloadCheckpoint(tmp_path, "same-search")

    assert completed_checkpoint.cached_page_count == 0
    assert completed_checkpoint.load_page(0, 0) is None


def test_checkpoint_invalidates_pages_when_source_total_changes(tmp_path):
    checkpoint = DownloadCheckpoint(tmp_path, "same-search")
    checkpoint.set_filter_totals([50])
    checkpoint.save_page(0, 0, b"<page>first</page>")

    assert checkpoint.set_filter_totals([51])

    assert checkpoint.cached_page_count == 0
    assert checkpoint.load_page(0, 0) is None


def test_checkpoint_removes_corrupt_compressed_page(tmp_path):
    checkpoint = DownloadCheckpoint(tmp_path, "same-search")
    corrupt_page = tmp_path / "page-000-00000000.xml.gz"
    corrupt_page.write_bytes(b"not gzip")

    assert checkpoint.load_page(0, 0) is None
    assert not corrupt_page.exists()


def test_gateway_identifies_target_and_invalidates_changed_search(tmp_path, mocker):
    mocker.patch.object(
        checkpoints, "application_data_directory", return_value=tmp_path
    )
    gateway = DownloadCheckpointGateway()
    target = tmp_path / "schools.sqlite3"
    filters = [SchoolFilters(region_code="15")]

    directory, fingerprint = gateway.prepare(target, filters)
    assert gateway.prepare(target, filters) == (directory, fingerprint)
    assert gateway.prepare(target, [SchoolFilters(region_code="13")])[1] != fingerprint
    assert gateway.prepare(tmp_path / "other.sqlite3", filters)[0] != directory

    target.write_bytes(b"existing database")
    assert gateway.prepare(target, filters)[1] != fingerprint


def test_gateway_marks_completed_before_cleanup_and_reports_cleanup_failure(
    tmp_path, mocker
):
    directory = tmp_path / "checkpoint"
    checkpoint = DownloadCheckpoint(directory, "search")
    checkpoint.save_page(0, 0, b"saved")
    mocker.patch.object(checkpoints.shutil, "rmtree", side_effect=OSError("locked"))

    assert DownloadCheckpointGateway().complete(directory) == "locked"
    assert directory.exists()
    assert DownloadCheckpoint(directory, "search").cached_page_count == 0


def test_gateway_removes_completed_checkpoint_and_accepts_missing_directory(tmp_path):
    directory = tmp_path / "checkpoint"
    DownloadCheckpoint(directory, "search")
    gateway = DownloadCheckpointGateway()

    assert gateway.complete(directory) is None
    assert not directory.exists()
    assert gateway.complete(directory) is None


def test_gateway_reports_failure_to_mark_checkpoint_complete(tmp_path, mocker):
    mark = mocker.patch.object(
        checkpoints,
        "run_downloader",
        return_value=subprocess.CompletedProcess([], 1, "", "read-only"),
    )
    remove = mocker.patch.object(checkpoints.shutil, "rmtree")

    assert DownloadCheckpointGateway().complete(tmp_path) == "read-only"
    mark.assert_called_once_with(["--complete-checkpoint", str(tmp_path)], timeout=15)
    remove.assert_not_called()


import subprocess
