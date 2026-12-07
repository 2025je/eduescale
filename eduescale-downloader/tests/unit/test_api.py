import pytest
from eduescale_contracts.schools import SchoolFilters

from eduescale_downloader import api


def test_download_snapshot_passes_filters_and_checkpoint(tmp_path, mocker):
    fetcher = mocker.patch.object(api, "_SchoolFetcher")
    output = tmp_path / "schools.eduescale-snapshot"
    filters = [SchoolFilters(region_code="01")]
    checkpoint = tmp_path / "checkpoint"

    api.download_snapshot(
        output, filters, checkpoint_dir=checkpoint, checkpoint_fingerprint="fingerprint"
    )

    fetcher.assert_called_once_with(
        output, filters, checkpoint_dir=checkpoint, checkpoint_fingerprint="fingerprint"
    )
    fetcher.return_value.run.assert_called_once_with()


def test_download_snapshot_rejects_incomplete_checkpoint_without_replacing_output(
    tmp_path,
):
    output = tmp_path / "schools.eduescale-snapshot"
    output.write_text("previous", encoding="utf-8")

    with pytest.raises(ValueError, match="checkpoint"):
        api.download_snapshot(
            output, [SchoolFilters()], checkpoint_dir=tmp_path / "checkpoint"
        )

    assert output.read_text(encoding="utf-8") == "previous"
