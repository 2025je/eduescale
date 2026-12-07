import hashlib
import io
import json
from copy import deepcopy
from importlib.resources import files
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from eduescale_contracts.schools import SchoolFilters, SchoolRecord
from eduescale_contracts.snapshot import (
    MAX_LINE_BYTES,
    SnapshotError,
    SnapshotReader,
    SnapshotWriter,
)
from eduescale_contracts.snapshot_v1 import snapshot_line_schema

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _record() -> SchoolRecord:
    return SchoolRecord(
        nombre="Colegio",
        direccion="",
        localidad="",
        cp="",
        turno="",
        alumnos=None,
        secciones=None,
        longitud=None,
        latitud=None,
        nivel="secundaria",
    )


def test_snapshot_stream_roundtrip_preserves_records():
    stream = io.BytesIO()
    writer = SnapshotWriter(stream, [SchoolFilters(region_code="15")])
    writer.append(_record())
    writer.finish(
        source_total=2,
        source_received=2,
        accepted_records=1,
        pages=1,
        retried=2,
        resumed=0,
    )

    stream.seek(0)
    reader = SnapshotReader(stream)
    assert reader.header.filters == [SchoolFilters(region_code="15")]
    assert list(reader.records()) == [_record()]
    assert reader.footer is not None
    assert reader.footer.unique_records == 1
    assert reader.footer.source_total == 2
    assert reader.footer.retried == 2


def test_incomplete_writer_cannot_finish():
    writer = SnapshotWriter(io.BytesIO(), [SchoolFilters()])
    with pytest.raises(SnapshotError, match="no está completa"):
        writer.finish(
            source_total=2,
            source_received=1,
            accepted_records=0,
            pages=1,
            retried=0,
            resumed=0,
        )


def test_rejects_oversized_and_missing_lines():
    with pytest.raises(SnapshotError, match="supera el límite"):
        SnapshotReader(io.BytesIO(b"x" * (MAX_LINE_BYTES + 1)))
    with pytest.raises(SnapshotError, match="incompleto"):
        SnapshotReader(io.BytesIO(b""))


@pytest.mark.parametrize("version", [b"true", b"1.0", b"2"])
def test_rejects_invalid_version(version):
    stream = io.BytesIO()
    SnapshotWriter(stream, [SchoolFilters()])
    data = stream.getvalue().replace(b'"version":1', b'"version":' + version)
    with pytest.raises(SnapshotError, match="Cabecera"):
        SnapshotReader(io.BytesIO(data))


@pytest.mark.parametrize("field", ["type", "format", "version"])
def test_rejects_missing_header_identifiers(field):
    stream = io.BytesIO()
    SnapshotWriter(stream, [SchoolFilters()])
    header = json.loads(stream.getvalue())
    del header[field]

    with pytest.raises(SnapshotError, match="Cabecera"):
        SnapshotReader(io.BytesIO(json.dumps(header).encode() + b"\n"))


def test_rejects_record_without_type(snapshot_lines):
    del snapshot_lines[1]["type"]
    data = b"".join(json.dumps(line).encode() + b"\n" for line in snapshot_lines)

    with pytest.raises(SnapshotError, match="Registro"):
        list(SnapshotReader(io.BytesIO(data)).records())


@pytest.fixture
def snapshot_lines():
    stream = io.BytesIO()
    writer = SnapshotWriter(stream, [SchoolFilters(region_code="15")])
    writer.append(_record())
    writer.finish(
        source_total=1,
        source_received=1,
        accepted_records=1,
        pages=1,
        retried=0,
        resumed=0,
    )
    return [json.loads(line) for line in stream.getvalue().splitlines()]


@pytest.fixture
def snapshot_validator():
    schema_path = files("eduescale_contracts").joinpath(
        "schemas", "snapshot-v1.schema.json"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    assert schema == snapshot_line_schema()
    return Draft202012Validator(schema, format_checker=FormatChecker())


def test_snapshot_schema_matches_serialized_lines(snapshot_lines, snapshot_validator):
    assert [line["type"] for line in snapshot_lines] == ["header", "record", "footer"]
    for line in snapshot_lines:
        snapshot_validator.validate(line)


def test_snapshot_v1_schema_is_frozen():
    schema_path = files("eduescale_contracts").joinpath(
        "schemas", "snapshot-v1.schema.json"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    canonical = json.dumps(schema, sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(canonical).hexdigest() == (
        "cdc154f4cd853c6e08e937ec2d2595eceffb97bdb88f79b0d68c45747c47180c"
    )


def test_shared_v1_fixture_satisfies_schema_and_reader(snapshot_validator):
    data = (FIXTURES / "snapshot-v1-valid.eduescale-snapshot").read_bytes()
    for line in data.splitlines():
        snapshot_validator.validate(json.loads(line))
    reader = SnapshotReader(io.BytesIO(data))
    assert [record.nombre for record in reader.records()] == ["Colegio contrato"]
    assert reader.footer is not None
    assert reader.footer.unique_records == 1


def test_historical_v1_fixture_preserves_filters_and_record(snapshot_validator):
    data = (FIXTURES / "snapshot-v1-historical.eduescale-snapshot").read_bytes()
    for line in data.splitlines():
        snapshot_validator.validate(json.loads(line))
    reader = SnapshotReader(io.BytesIO(data))
    assert reader.header.filters == [
        SchoolFilters(
            region_code="04",
            province_code="0401",
            district_code="040101",
            management=("publica_directa", "publica_convenio", "privada"),
            level=(
                "inicial",
                "primaria",
                "secundaria",
                "basica_alternativa",
                "educacion_especial",
                "superior_pedagogica",
                "superior_artistica",
                "superior_tecnologica",
                "cetpro",
            ),
        )
    ]
    assert list(reader.records()) == [
        SchoolRecord(
            nombre="Colegio historico",
            direccion="Av. Central 123",
            localidad="Centro",
            cp="04001",
            turno="Manana",
            alumnos=None,
            secciones=0,
            longitud=None,
            latitud=None,
            distrito="Distrito",
            provincia="Provincia",
            region="Region",
            gestion="privada",
            gestion_dependencia=None,
            nivel="cetpro",
            codigo_local="000001",
        )
    ]
    assert reader.footer is not None
    assert reader.footer.unique_records == 1


@pytest.mark.parametrize("fixture", ["corrupt", "no-version"])
def test_shared_invalid_v1_fixtures_are_rejected(fixture):
    data = (FIXTURES / f"snapshot-v1-{fixture}.eduescale-snapshot").read_bytes()
    with pytest.raises(SnapshotError):
        list(SnapshotReader(io.BytesIO(data)).records())


@pytest.mark.parametrize(
    ("line_index", "change"),
    [
        (0, lambda line: line.update(version=2)),
        (0, lambda line: line.update(filters=[])),
        (0, lambda line: line.update(created_at="not-a-date")),
        (1, lambda line: line["data"].pop("codigo_local")),
        (1, lambda line: line["data"].update(unknown=True)),
        (2, lambda line: line.update(sha256="invalid")),
    ],
)
def test_snapshot_schema_rejects_malformed_lines(
    snapshot_lines, snapshot_validator, line_index, change
):
    line = deepcopy(snapshot_lines[line_index])
    change(line)
    assert not snapshot_validator.is_valid(line)


def test_reader_checks_cross_line_counts_not_expressed_by_schema(
    snapshot_lines, snapshot_validator
):
    def as_bytes():
        return b"".join(
            json.dumps(line, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
            for line in snapshot_lines
        )

    assert len(list(SnapshotReader(io.BytesIO(as_bytes())).records())) == 1
    snapshot_lines[2]["unique_records"] = 0
    for line in snapshot_lines:
        snapshot_validator.validate(line)
    with pytest.raises(SnapshotError, match="no superan la validación"):
        list(SnapshotReader(io.BytesIO(as_bytes())).records())
