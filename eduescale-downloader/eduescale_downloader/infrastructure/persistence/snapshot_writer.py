import os
import tempfile
from pathlib import Path
from typing import BinaryIO, Protocol

from eduescale_contracts.schools import SchoolFilters, SchoolRecord
from eduescale_contracts.snapshot import SnapshotWriter


class ExtractionState(Protocol):
    output: Path
    filters: list[SchoolFilters]
    count_received: bool
    items_received: int
    accepted_items_received: int
    expected_total: int
    unique_items_received: int
    pages_received: int
    pages_retried: int
    resumed_pages: int
    failed_pages: dict[tuple[int, int], str]


class SchoolDataWriter:
    def __init__(self, state: ExtractionState):
        self._state = state
        self._temporary_path: Path | None = None
        self._stream: BinaryIO | None = None
        self._writer: SnapshotWriter | None = None
        self.row_count = 0

    def open(self) -> None:
        self._state.output.parent.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(
            prefix=".eduescale-snapshot-",
            suffix=".tmp",
            dir=self._state.output.parent,
        )
        self._temporary_path = Path(name)
        try:
            stream = os.fdopen(descriptor, "wb")
        except OSError:
            os.close(descriptor)
            self._temporary_path.unlink(missing_ok=True)
            raise
        self._stream = stream
        try:
            self._writer = SnapshotWriter(stream, self._state.filters)
        except Exception:
            self.abort()
            raise

    def append(self, item: dict[str, object]) -> None:
        if self._writer is None:
            raise RuntimeError("El snapshot de la extracción no está abierto.")
        self._writer.append(SchoolRecord.model_validate(item))
        self.row_count += 1

    def finish(self) -> None:
        state = self._state
        try:
            if self._writer is None or self._stream is None:
                raise RuntimeError("El snapshot de la extracción no está abierto.")
            if not state.count_received:
                raise RuntimeError("No se pudo obtener el total de ESCALE.")
            if (
                state.items_received != state.expected_total
                or self.row_count != state.unique_items_received
                or state.failed_pages
            ):
                raise RuntimeError(
                    "Extracción incompleta: se esperaban "
                    f"{state.expected_total} resultados y se recibieron "
                    f"{state.items_received}; páginas fallidas: {state.failed_pages}."
                )
            self._writer.finish(
                source_total=state.expected_total,
                source_received=state.items_received,
                accepted_records=state.accepted_items_received,
                pages=state.pages_received,
                retried=state.pages_retried,
                resumed=state.resumed_pages,
            )
            self._stream.close()
            self._stream = None
            if self._temporary_path is None:
                raise RuntimeError("No se preparó el snapshot temporal.")
            os.replace(self._temporary_path, state.output)
            self._temporary_path = None
        finally:
            self.abort()

    def abort(self) -> None:
        if self._stream is not None:
            self._stream.close()
            self._stream = None
        if self._temporary_path is not None:
            self._temporary_path.unlink(missing_ok=True)
            self._temporary_path = None
