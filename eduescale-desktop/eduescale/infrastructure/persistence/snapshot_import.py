import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from eduescale_contracts.snapshot import SnapshotReader

from eduescale.application.errors import SearchCancelled
from eduescale.infrastructure.persistence.school_data_writer import SchoolDataWriter


@dataclass
class _ImportState:
    output: Path
    started_monotonic: float
    count_received: bool = False
    items_received: int = 0
    expected_total: int = 0
    unique_items_received: int = 0
    pages_received: int = 0
    pages_retried: int = 0
    resumed_pages: int = 0
    failed_pages: dict[tuple[int, int], str] = field(default_factory=dict)


def import_snapshot(
    snapshot_path: Path,
    output_path: Path,
    cancelled: Callable[[], bool],
    *,
    started_monotonic: float | None = None,
) -> tuple[int, int, int]:
    state = _ImportState(
        output_path,
        time.monotonic() if started_monotonic is None else started_monotonic,
    )
    writer = SchoolDataWriter(state)
    with snapshot_path.open("rb") as stream:
        reader = SnapshotReader(stream)
        try:
            writer.open()
            for record in reader.records():
                if cancelled():
                    raise SearchCancelled
                writer.append(record.model_dump(mode="json"))
            if cancelled():
                raise SearchCancelled
            footer = reader.footer
            if footer is None:
                raise RuntimeError("No se validó el cierre del snapshot.")
            state.count_received = True
            state.items_received = footer.source_received
            state.expected_total = footer.source_total
            state.unique_items_received = footer.unique_records
            state.pages_received = footer.pages
            state.pages_retried = footer.retried
            state.resumed_pages = footer.resumed
            writer.finish()
            return footer.source_total, footer.unique_records, footer.pages
        finally:
            writer.abort()
