import io
from pathlib import Path

import pytest
from eduescale_contracts.schools import SchoolFilters, SchoolRecord
from eduescale_contracts.snapshot import SnapshotError, SnapshotReader, SnapshotWriter

from eduescale.application.errors import SearchCancelled
from eduescale.infrastructure.persistence.local_database import (
    SqliteOfflineDatabaseRepository,
)
from eduescale.infrastructure.persistence.snapshot_import import import_snapshot

FIXTURES = (
    Path(__file__).resolve().parents[5] / "eduescale-contracts" / "tests" / "fixtures"
)


def _record() -> SchoolRecord:
    return SchoolRecord(
        nombre="Colegio",
        direccion="",
        localidad="",
        cp="",
        turno="",
        alumnos=10,
        secciones=1,
        longitud=-77,
        latitud=-12,
        gestion="publica",
        gestion_dependencia="A4",
        nivel="primaria",
        codigo_local="000123",
    )


def _snapshot() -> bytes:
    stream = io.BytesIO()
    writer = SnapshotWriter(stream, [SchoolFilters()])
    writer.append(_record())
    writer.finish(
        source_total=2,
        source_received=2,
        accepted_records=1,
        pages=1,
        retried=0,
        resumed=0,
    )
    return stream.getvalue()


def test_snapshot_roundtrip_and_import(tmp_path):
    path = tmp_path / "schools.eduescale-snapshot"
    path.write_bytes(_snapshot())
    database = tmp_path / "schools.sqlite3"

    assert import_snapshot(path, database, lambda: False) == (2, 1, 1)
    records = []
    SqliteOfflineDatabaseRepository().stream_schools(
        database, lambda: False, records.extend
    )
    assert len(records) == 1
    assert records[0]["gestion_dependencia"] == "A4"
    assert records[0]["nivel"] == "primaria"


@pytest.mark.parametrize(
    ("fixture", "expected_counts", "name", "management", "level"),
    [
        ("valid", (2, 1, 1), "Colegio contrato", "publica", "primaria"),
        ("historical", (1, 1, 1), "Colegio historico", "privada", "cetpro"),
    ],
)
def test_imports_shared_v1_fixture(
    tmp_path, fixture, expected_counts, name, management, level
):
    path = FIXTURES / f"snapshot-v1-{fixture}.eduescale-snapshot"
    database = tmp_path / "schools.sqlite3"

    assert import_snapshot(path, database, lambda: False) == expected_counts
    records = []
    SqliteOfflineDatabaseRepository().stream_schools(
        database, lambda: False, records.extend
    )
    assert len(records) == 1
    assert records[0]["nombre"] == name
    assert records[0]["gestion"] == management
    assert records[0]["nivel"] == level


@pytest.mark.parametrize("fixture", ["corrupt", "no-version"])
def test_shared_invalid_v1_fixture_does_not_replace_database(tmp_path, fixture):
    path = FIXTURES / f"snapshot-v1-{fixture}.eduescale-snapshot"
    database = tmp_path / "schools.sqlite3"
    database.write_bytes(b"previous")

    with pytest.raises(SnapshotError):
        import_snapshot(path, database, lambda: False)
    assert database.read_bytes() == b"previous"


@pytest.mark.parametrize("damage", ["truncated", "tampered", "trailing", "version"])
def test_invalid_snapshot_does_not_replace_database(tmp_path, damage):
    payload = _snapshot()
    if damage == "truncated":
        payload = payload.rsplit(b"\n", 2)[0] + b"\n"
    elif damage == "tampered":
        payload = payload.replace(b"Colegio", b"Falsificado")
    elif damage == "trailing":
        payload += b"{}\n"
    else:
        payload = payload.replace(b'"version":1', b'"version":2', 1)
    path = tmp_path / "schools.eduescale-snapshot"
    path.write_bytes(payload)
    database = tmp_path / "schools.sqlite3"
    database.write_bytes(b"previous")

    with pytest.raises(SnapshotError):
        import_snapshot(path, database, lambda: False)
    assert database.read_bytes() == b"previous"


@pytest.mark.parametrize(
    "offset",
    [
        0,
        1,
        25,
        "header-end",
        "record-start",
        "record-middle",
        "record-end",
        "footer-start",
        -2,
        -1,
    ],
)
def test_truncated_snapshot_does_not_replace_database(tmp_path, offset):
    payload = (FIXTURES / "snapshot-v1-valid.eduescale-snapshot").read_bytes()
    header_end = payload.index(b"\n") + 1
    record_end = payload.index(b"\n", header_end) + 1
    offsets = {
        "header-end": header_end,
        "record-start": header_end + 1,
        "record-middle": (header_end + record_end) // 2,
        "record-end": record_end,
        "footer-start": record_end + 1,
    }
    position = offsets[offset] if isinstance(offset, str) else offset
    path = tmp_path / "truncated.eduescale-snapshot"
    path.write_bytes(payload[:position])
    database = tmp_path / "schools.sqlite3"
    database.write_bytes(b"previous")

    with pytest.raises(SnapshotError):
        import_snapshot(path, database, lambda: False)
    assert database.read_bytes() == b"previous"


@pytest.mark.parametrize(
    ("original", "replacement"),
    [
        (b'"region_code":"15"', b'"region_code":"16"'),
        (b"Colegio contrato", b"Colegio alterado"),
        (b'"source_total":2', b'"source_total":3'),
        (b'"sha256":"f', b'"sha256":"0'),
    ],
)
def test_altered_snapshot_does_not_replace_database(tmp_path, original, replacement):
    payload = (FIXTURES / "snapshot-v1-valid.eduescale-snapshot").read_bytes()
    assert payload.count(original) == 1
    path = tmp_path / "altered.eduescale-snapshot"
    path.write_bytes(payload.replace(original, replacement))
    database = tmp_path / "schools.sqlite3"
    database.write_bytes(b"previous")

    with pytest.raises(SnapshotError):
        import_snapshot(path, database, lambda: False)
    assert database.read_bytes() == b"previous"


def test_cancelled_import_preserves_database(tmp_path):
    path = tmp_path / "schools.eduescale-snapshot"
    path.write_bytes(_snapshot())
    database = tmp_path / "schools.sqlite3"
    database.write_bytes(b"previous")

    with pytest.raises(SearchCancelled):
        import_snapshot(path, database, lambda: True)
    assert database.read_bytes() == b"previous"


def test_reader_rejects_reuse():
    reader = SnapshotReader(io.BytesIO(_snapshot()))
    assert list(reader.records()) == [_record()]
    with pytest.raises(SnapshotError, match="ya fue leído"):
        list(reader.records())
