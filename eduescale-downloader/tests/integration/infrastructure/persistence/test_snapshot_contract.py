from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from eduescale_contracts.schools import SchoolFilters, SchoolRecord

from eduescale_downloader.infrastructure.persistence.snapshot_writer import (
    SchoolDataWriter,
)

FIXTURE = (
    Path(__file__).resolve().parents[5]
    / "eduescale-contracts"
    / "tests"
    / "fixtures"
    / "snapshot-v1-valid.eduescale-snapshot"
)


def test_downloader_emits_shared_v1_fixture(tmp_path, mocker):
    clock = mocker.patch("eduescale_contracts.snapshot.datetime")
    clock.now.return_value = datetime(2026, 1, 1, tzinfo=timezone.utc)
    state = SimpleNamespace(
        output=tmp_path / "schools.eduescale-snapshot",
        filters=[SchoolFilters(region_code="15")],
        count_received=True,
        items_received=2,
        accepted_items_received=1,
        expected_total=2,
        unique_items_received=1,
        pages_received=1,
        pages_retried=0,
        resumed_pages=0,
        failed_pages={},
    )
    record = SchoolRecord(
        nombre="Colegio contrato",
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
    writer = SchoolDataWriter(state)

    writer.open()
    writer.append(record.model_dump())
    writer.finish()

    assert state.output.read_bytes() == FIXTURE.read_bytes()
