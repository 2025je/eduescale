"""Formato NDJSON versionado para intercambiar una descarga completa."""

import hashlib
import json
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import BinaryIO

from pydantic import BaseModel, ValidationError

import eduescale_contracts.snapshot_v1 as v1
from eduescale_contracts.schools import SchoolFilters, SchoolRecord

MAX_LINE_BYTES = 1024 * 1024
SNAPSHOT_EXTENSION = ".eduescale-snapshot"


class SnapshotError(ValueError):
    """El snapshot no es válido o está incompleto."""


def _encoded(model: BaseModel) -> bytes:
    line = model.model_dump_json().encode("utf-8") + b"\n"
    if len(line) > MAX_LINE_BYTES:
        raise SnapshotError("Una línea del snapshot supera el límite permitido.")
    return line


def _write_all(stream: BinaryIO, line: bytes) -> None:
    remaining = memoryview(line)
    while remaining:
        written = stream.write(remaining)
        if written is None or written <= 0:
            raise SnapshotError("No se pudo escribir el snapshot completo.")
        remaining = remaining[written:]


class SnapshotWriter:
    def __init__(self, stream: BinaryIO, filters: list[SchoolFilters]):
        if not filters:
            raise SnapshotError("Se requiere al menos un filtro.")
        self._stream = stream
        self._digest = hashlib.sha256()
        self._count = 0
        self._finished = False
        self._write(
            v1.SnapshotHeader(
                type="header",
                format="eduescale-snapshot",
                version=1,
                created_at=datetime.now(timezone.utc),
                filters=filters,
            )
        )

    def _write(self, model: BaseModel) -> None:
        line = _encoded(model)
        _write_all(self._stream, line)
        self._digest.update(line)

    def append(self, record: SchoolRecord) -> None:
        if self._finished:
            raise SnapshotError("El snapshot ya está cerrado.")
        self._write(v1.SnapshotRecord(type="record", data=record))
        self._count += 1

    def finish(
        self,
        *,
        source_total: int,
        source_received: int,
        accepted_records: int,
        pages: int,
        retried: int,
        resumed: int,
    ) -> v1.SnapshotFooter:
        if self._finished:
            raise SnapshotError("El snapshot ya está cerrado.")
        if (
            source_total != source_received
            or accepted_records > source_received
            or accepted_records < self._count
        ):
            raise SnapshotError("La descarga no está completa.")
        footer = v1.SnapshotFooter(
            type="footer",
            source_total=source_total,
            source_received=source_received,
            accepted_records=accepted_records,
            unique_records=self._count,
            pages=pages,
            retried=retried,
            resumed=resumed,
            sha256=self._digest.hexdigest(),
        )
        _write_all(self._stream, _encoded(footer))
        self._finished = True
        return footer


class SnapshotReader:
    def __init__(self, stream: BinaryIO):
        self._stream = stream
        self._digest = hashlib.sha256()
        self._consumed = False
        self.footer: v1.SnapshotFooter | None = None
        line = self._read_line()
        try:
            self.header = v1.SnapshotHeader.model_validate_json(line)
        except ValidationError as error:
            raise SnapshotError("Cabecera de snapshot no válida.") from error
        if not self.header.filters or self.header.created_at.utcoffset() is None:
            raise SnapshotError("Los metadatos del snapshot no son válidos.")
        self._digest.update(line)

    def _read_line(self) -> bytes:
        line = self._stream.readline(MAX_LINE_BYTES + 1)
        if not line:
            raise SnapshotError("El snapshot está incompleto.")
        if len(line) > MAX_LINE_BYTES:
            raise SnapshotError("Una línea del snapshot supera el límite permitido.")
        if not line.endswith(b"\n"):
            raise SnapshotError("El snapshot contiene una línea incompleta.")
        return line

    def records(self) -> Iterator[SchoolRecord]:
        if self._consumed:
            raise SnapshotError("El snapshot ya fue leído.")
        self._consumed = True
        count = 0
        while True:
            line = self._read_line()
            try:
                payload = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise SnapshotError("El snapshot contiene JSON no válido.") from error
            if not isinstance(payload, dict):
                raise SnapshotError("El snapshot contiene una entrada no válida.")
            if payload.get("type") == "footer":
                try:
                    footer = v1.SnapshotFooter.model_validate(payload)
                except ValidationError as error:
                    raise SnapshotError("Cierre de snapshot no válido.") from error
                if (
                    footer.unique_records != count
                    or footer.source_total != footer.source_received
                    or footer.accepted_records > footer.source_received
                    or footer.accepted_records < footer.unique_records
                    or footer.sha256 != self._digest.hexdigest()
                ):
                    raise SnapshotError(
                        "Los datos del snapshot no superan la validación."
                    )
                if self._stream.read(1):
                    raise SnapshotError("Hay datos después del cierre del snapshot.")
                self.footer = footer
                return
            try:
                record = v1.SnapshotRecord.model_validate(payload)
            except ValidationError as error:
                raise SnapshotError("Registro de snapshot no válido.") from error
            self._digest.update(line)
            count += 1
            yield record.data
