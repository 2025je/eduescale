"""Public API for downloading ESCALE snapshots."""

from pathlib import Path

from eduescale_contracts.schools import SchoolFilters

from eduescale_downloader.infrastructure.escale.school_fetcher import (
    SchoolFetcher as _SchoolFetcher,
)


def download_snapshot(
    output: Path,
    filters: list[SchoolFilters],
    *,
    checkpoint_dir: Path | None = None,
    checkpoint_fingerprint: str | None = None,
) -> None:
    """Download a complete snapshot, preserving the previous output on failure."""
    _SchoolFetcher(
        output,
        filters,
        checkpoint_dir=checkpoint_dir,
        checkpoint_fingerprint=checkpoint_fingerprint,
    ).run()
