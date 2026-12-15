import pytest
from eduescale_contracts.events import (
    EVENT_MARKER,
    ProgressEvent,
    SchoolBatchEvent,
    TotalEvent,
    encode_event,
)
from eduescale_contracts.schools import SchoolRecord

from eduescale.gui.adapters.download_output_parser import (
    DownloadOutputParseError,
    DownloadOutputParser,
    DownloadTotal,
    SchoolBatch,
)
from eduescale.gui.services.progress import ProgressMetrics


def test_parses_total_and_progress_metrics():
    parser = DownloadOutputParser()
    progress = ProgressEvent(
        received=50,
        total=100,
        accepted=50,
        unique=48,
        pages=2,
        resumed=1,
        retried=3,
        failed=4,
    )

    assert parser.parse_line(
        "INFO " + EVENT_MARKER + encode_event(TotalEvent(total=100))
    ) == DownloadTotal(100)
    assert parser.parse_line(EVENT_MARKER + encode_event(progress)) == ProgressMetrics(
        received=50,
        total=100,
        unique=48,
        pages=2,
        failed=4,
        resumed=1,
        retried=3,
        accepted=50,
    )


def test_parses_live_school_batches():
    record = SchoolRecord(
        nombre="Colegio",
        direccion="",
        localidad="",
        cp="",
        turno="",
        alumnos=None,
        secciones=None,
        longitud=None,
        latitud=None,
        nivel="primaria",
        codigo_local="000123",
    )

    assert DownloadOutputParser().parse_line(
        "INFO " + EVENT_MARKER + encode_event(SchoolBatchEvent(schools=[record]))
    ) == SchoolBatch([record.model_dump(mode="json")])


@pytest.mark.parametrize(
    "payload",
    (
        "{invalid json}",
        '{"version":1,"type":"schools","schools":{}}',
        '{"version":1,"type":"schools","schools":[null]}',
    ),
)
def test_rejects_malformed_live_school_batches(payload):
    with pytest.raises(DownloadOutputParseError):
        DownloadOutputParser().parse_line(EVENT_MARKER + payload)


@pytest.mark.parametrize(
    "line",
    (
        "SCRAPE_TOTAL=100",
        "SCRAPE_PROGRESS=50/100 UNIQUE=48 PAGES=2 FAILED=4",
        'SCRAPE_SCHOOLS=[{"codigo_local":"000123"}]',
    ),
)
def test_ignores_legacy_messages(line):
    assert DownloadOutputParser().parse_line(line) is None


def test_rejects_unknown_event_version():
    line = EVENT_MARKER + '{"version":2,"type":"total","total":1}'
    with pytest.raises(DownloadOutputParseError):
        DownloadOutputParser().parse_line(line)
