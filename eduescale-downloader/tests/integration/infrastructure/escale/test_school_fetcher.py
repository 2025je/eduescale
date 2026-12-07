import gzip
import json
import logging
import threading
import time
import zlib
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest
from eduescale_contracts.events import (
    EVENT_MARKER,
    ProgressEvent,
    SchoolBatchEvent,
    TotalEvent,
    decode_event,
)
from eduescale_contracts.schools import SchoolFilters
from eduescale_contracts.snapshot import SnapshotReader

from eduescale_downloader.infrastructure.escale import school_fetcher
from eduescale_downloader.infrastructure.escale.school_fetcher import SchoolFetcher
from eduescale_downloader.infrastructure.persistence.checkpoints import (
    DownloadCheckpoint,
)


def _xml(numbers):
    items = "".join(
        f"<items><cenEdu>Colegio {number}</cenEdu>"
        f"<codlocal>{number:06}</codlocal>"
        "<nivelModalidad><idCodigo>B0</idCodigo><valor>Primaria</valor>"
        "</nivelModalidad><nlongIE>-77</nlongIE><nlatIE>-12</nlatIE></items>"
        for number in numbers
    )
    return f"<instituciones>{items}</instituciones>".encode()


def _fetcher(tmp_path, handler, filters=None, **kwargs):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return SchoolFetcher(
        tmp_path / "schools.eduescale-snapshot",
        filters or [SchoolFilters()],
        client=client,
        download_delay=0,
        **kwargs,
    )


def test_fetches_pages_after_all_counts_deduplicates_and_emits_progress(
    tmp_path, caplog
):
    calls = []
    lock = threading.Lock()

    def handler(request):
        with lock:
            calls.append(request)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="51")
        offset = int(request.url.params["start"])
        return httpx.Response(200, content=_xml(range(offset, min(offset + 50, 51))))

    filters = [
        SchoolFilters(region_code="01"),
        SchoolFilters(region_code="02"),
        SchoolFilters(region_code="01"),
    ]
    fetcher = _fetcher(tmp_path, handler, filters)
    caplog.set_level(logging.INFO)
    fetcher.run()
    assert fetcher.items_received == 102
    assert fetcher.unique_items_received == 51
    assert fetcher.pages_received == 4
    paths = [call.url.path for call in calls]
    assert sum(path.endswith("/cuenta") for path in paths) == 2
    assert max(
        index for index, path in enumerate(paths) if path.endswith("/cuenta")
    ) < min(
        index for index, path in enumerate(paths) if path.endswith("/instituciones")
    )
    with fetcher.output.open("rb") as stream:
        assert len(list(SnapshotReader(stream).records())) == 51
    events = [
        decode_event(record.message.split(EVENT_MARKER, 1)[1])
        for record in caplog.records
        if EVENT_MARKER in record.message
    ]
    assert TotalEvent(total=102) in events
    assert (
        sum(
            len(event.schools)
            for event in events
            if isinstance(event, SchoolBatchEvent)
        )
        == 51
    )
    assert any(
        isinstance(event, ProgressEvent)
        and event.received == 102
        and event.unique == 51
        for event in events
    )


def test_page_downloads_are_concurrent_and_bounded(tmp_path):
    barrier = threading.Barrier(4)
    lock = threading.Lock()
    active = 0
    peak = 0

    def handler(request):
        nonlocal active, peak
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="250")
        offset = int(request.url.params["start"])
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            if offset < 200:
                barrier.wait(timeout=5)
            return httpx.Response(200, content=_xml(range(offset, offset + 50)))
        finally:
            with lock:
                active -= 1

    fetcher = _fetcher(tmp_path, handler)
    fetcher.run()
    assert peak == 4
    assert fetcher.items_received == 250
    assert fetcher.pages_received == 5


@pytest.mark.parametrize(
    "bad_page",
    [b"<instituciones>", _xml([]), _xml([1]).replace(b"-77", b"nan")],
)
def test_invalid_pages_are_retried_and_do_not_replace_existing_output(
    tmp_path, bad_page, caplog
):
    calls = []

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        calls.append(request)
        return httpx.Response(200, content=bad_page)

    output = tmp_path / "schools.eduescale-snapshot"
    output.write_bytes(b"previous")
    checkpoint_dir = tmp_path / "checkpoint"
    fetcher = _fetcher(
        tmp_path,
        handler,
        checkpoint_dir=checkpoint_dir,
        checkpoint_fingerprint="fingerprint",
    )
    caplog.set_level(logging.INFO)
    with pytest.raises(RuntimeError, match="Extracción incompleta"):
        fetcher.run()
    assert len(calls) == 4
    assert output.read_bytes() == b"previous"
    assert fetcher.pages_retried == 3
    assert fetcher.items_received == 0
    assert not any('"type":"schools"' in record.message for record in caplog.records)
    manifest = json.loads(
        (checkpoint_dir / "manifest.json").read_text(encoding="utf-8")
    )
    assert len(manifest["last_failures"]) == 1
    assert list(tmp_path.glob("eduescale-*.sqlite3")) == []


def test_retries_http_and_interrupted_connections(tmp_path, monkeypatch):
    monkeypatch.setattr(
        school_fetcher.EscaleHttpClient, "_sleep_retry", lambda *_: None
    )
    attempts = 0

    def handler(request):
        nonlocal attempts
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        attempts += 1
        if attempts == 1:
            raise httpx.ReadError("interrupted", request=request)
        if attempts == 2:
            return httpx.Response(429)
        return httpx.Response(200, content=_xml([1]))

    fetcher = _fetcher(tmp_path, handler)
    fetcher.run()
    assert attempts == 3
    assert fetcher.pages_retried == 2
    assert fetcher.unique_items_received == 1


@pytest.mark.parametrize(
    ("header", "expected"),
    [("3", 3), ("30", 30), ("0" * 5000 + "30", 30), ("invalid", 0.5)],
)
def test_retry_after_is_honored_within_limit(tmp_path, monkeypatch, header, expected):
    delays = []
    monkeypatch.setattr(
        school_fetcher.EscaleHttpClient,
        "_sleep_retry",
        lambda _, delay: delays.append(delay),
    )
    attempts = 0

    def handler(request):
        nonlocal attempts
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": header})
        return httpx.Response(200, content=_xml([1]))

    fetcher = _fetcher(tmp_path, handler)
    fetcher.run()
    assert delays == [expected]
    assert fetcher.pages_retried == 1


@pytest.mark.parametrize(
    "header",
    [
        "31",
        "9" * 5000,
        format_datetime(datetime.now(timezone.utc) + timedelta(days=1), usegmt=True),
    ],
)
def test_long_retry_after_stops_download_and_preserves_output(
    tmp_path, monkeypatch, header
):
    delays = []
    monkeypatch.setattr(
        school_fetcher.EscaleHttpClient,
        "_sleep_retry",
        lambda _, delay: delays.append(delay),
    )
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        return httpx.Response(429, headers={"Retry-After": header})

    fetcher = _fetcher(tmp_path, handler)
    fetcher.output.write_bytes(b"previous")
    with pytest.raises(school_fetcher.RetryAfterTooLongFailure, match="30 segundos"):
        fetcher.run()
    assert sum(path.endswith("/instituciones") for path in calls) == 1
    assert delays == []
    assert fetcher.output.read_bytes() == b"previous"

    with pytest.raises(school_fetcher.RetryAfterTooLongFailure):
        fetcher._request(fetcher._client, "https://escale.minedu.gob.pe/another")
    assert sum(path.endswith("/instituciones") for path in calls) == 1
    assert len(calls) == 3


def test_long_retry_after_on_robots_does_not_skip_rules(tmp_path):
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(429, headers={"Retry-After": "31"})

    fetcher = _fetcher(tmp_path, handler)
    with pytest.raises(school_fetcher.RetryAfterTooLongFailure, match="30 segundos"):
        fetcher.run()
    assert calls == ["/robots.txt"]
    assert not fetcher.output.exists()


def test_long_retry_after_interrupts_other_page_retry_waits(tmp_path, monkeypatch):
    retry_waiting = threading.Event()
    original_sleep = school_fetcher.EscaleHttpClient._sleep_retry
    calls = []

    def observe_sleep(http, delay):
        retry_waiting.set()
        original_sleep(http, delay)

    monkeypatch.setattr(school_fetcher.EscaleHttpClient, "_sleep_retry", observe_sleep)

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="100")
        offset = int(request.url.params["start"])
        calls.append(offset)
        if offset == 50:
            assert retry_waiting.wait(5)
            return httpx.Response(429, headers={"Retry-After": "31"})
        return httpx.Response(429, headers={"Retry-After": "30"})

    fetcher = _fetcher(tmp_path, handler)
    fetcher.output.write_bytes(b"previous")
    started = time.monotonic()
    with pytest.raises(school_fetcher.RetryAfterTooLongFailure, match="30 segundos"):
        fetcher.run()
    assert time.monotonic() - started < 10
    assert sorted(calls) == [0, 50]
    assert fetcher.output.read_bytes() == b"previous"


def test_retry_after_http_date_is_honored(tmp_path, monkeypatch):
    delays = []
    monkeypatch.setattr(
        school_fetcher.EscaleHttpClient,
        "_sleep_retry",
        lambda _, delay: delays.append(delay),
    )
    attempts = 0
    header = format_datetime(
        datetime.now(timezone.utc) + timedelta(seconds=10), usegmt=True
    )

    def handler(request):
        nonlocal attempts
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, headers={"Retry-After": header})
        return httpx.Response(200, content=_xml([1]))

    _fetcher(tmp_path, handler).run()
    assert len(delays) == 1
    assert 8 <= delays[0] <= 10


def test_oversized_stream_is_stopped_and_existing_output_is_preserved(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(school_fetcher, "MAX_RESPONSE_BYTES", 256, raising=False)
    chunks_read = []

    class OversizedStream(httpx.SyncByteStream):
        def __iter__(self):
            for chunk in (b"a" * 200, b"b" * 100, b"c" * 100):
                chunks_read.append(len(chunk))
                yield chunk

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        return httpx.Response(200, stream=OversizedStream())

    fetcher = _fetcher(tmp_path, handler)
    fetcher.output.write_bytes(b"previous")
    with pytest.raises(RuntimeError, match="supera el límite"):
        fetcher.run()
    assert chunks_read == [200, 100]
    assert fetcher.output.read_bytes() == b"previous"


def test_xml_entities_are_rejected_without_publishing(tmp_path):
    body = (
        b'<!DOCTYPE instituciones [<!ENTITY colegio "Nombre expandido">]>'
        b"<instituciones><items><cenEdu>&colegio;</cenEdu>"
        b"<nivelModalidad><idCodigo>B0</idCodigo></nivelModalidad>"
        b"</items></instituciones>"
    )

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        return httpx.Response(200, content=body)

    fetcher = _fetcher(tmp_path, handler)
    fetcher.output.write_bytes(b"previous")
    with pytest.raises(RuntimeError, match="Extracción incompleta"):
        fetcher.run()
    assert fetcher.output.read_bytes() == b"previous"


@pytest.mark.parametrize(
    ("encoding", "compress"),
    [("gzip", gzip.compress), ("deflate", zlib.compress)],
)
def test_compressed_pages_are_decoded_with_a_bounded_size(
    tmp_path, monkeypatch, encoding, compress
):
    monkeypatch.setattr(school_fetcher, "MAX_RESPONSE_BYTES", 256)
    body = _xml([1])
    assert len(body) < 256

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        return httpx.Response(
            200,
            headers={"Content-Encoding": encoding},
            stream=httpx.ByteStream(compress(body)),
        )

    fetcher = _fetcher(tmp_path, handler)
    fetcher.run()
    assert fetcher.unique_items_received == 1


@pytest.mark.parametrize(
    ("encoding", "compress"),
    [("gzip", gzip.compress), ("deflate", zlib.compress)],
)
def test_compressed_expansion_over_limit_is_rejected(
    tmp_path, monkeypatch, encoding, compress
):
    monkeypatch.setattr(school_fetcher, "MAX_RESPONSE_BYTES", 256)
    compressed = compress(b"x" * 4096)
    assert len(compressed) < 256

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        return httpx.Response(
            200,
            headers={"Content-Encoding": encoding},
            stream=httpx.ByteStream(compressed),
        )

    fetcher = _fetcher(tmp_path, handler)
    fetcher.output.write_bytes(b"previous")
    with pytest.raises(RuntimeError, match="supera el límite"):
        fetcher.run()
    assert fetcher.output.read_bytes() == b"previous"


@pytest.mark.parametrize(
    ("encoding", "compress"),
    [("gzip", gzip.compress), ("deflate", zlib.compress)],
)
@pytest.mark.parametrize("damage", ["truncated", "corrupt"])
def test_damaged_compressed_response_is_rejected(tmp_path, encoding, compress, damage):
    body = compress(_xml([1]))
    body = body[:-1] if damage == "truncated" else body[:-1] + bytes([body[-1] ^ 1])

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        return httpx.Response(
            200,
            headers={"Content-Encoding": encoding},
            stream=httpx.ByteStream(body),
        )

    fetcher = _fetcher(tmp_path, handler)
    fetcher.output.write_bytes(b"previous")
    with pytest.raises(RuntimeError, match="Extracción incompleta"):
        fetcher.run()
    assert fetcher.output.read_bytes() == b"previous"


def test_oversized_robots_response_aborts_instead_of_skipping_rules(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(school_fetcher, "MAX_RESPONSE_BYTES", 32)
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200, text="x" * 33)

    fetcher = _fetcher(tmp_path, handler)
    with pytest.raises(school_fetcher.ResponseFailure, match="supera el límite"):
        fetcher.run()
    assert calls == ["/robots.txt"]
    assert not fetcher.output.exists()


@pytest.mark.parametrize("extra", [0, 1])
def test_response_size_limit_at_exact_eight_mib(tmp_path, extra):
    class LargeStream(httpx.SyncByteStream):
        def __iter__(self):
            for _ in range(128):
                yield b"a" * 65536
            if extra:
                yield b"x"

    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, stream=LargeStream())
        )
    )
    fetcher = SchoolFetcher(
        tmp_path / "schools.sqlite3", [SchoolFilters()], download_delay=0
    )
    if extra:
        with pytest.raises(school_fetcher.ResponseFailure, match="supera el límite"):
            fetcher._request(client, "https://example.test/data")
    else:
        response, retries = fetcher._request(client, "https://example.test/data")
        assert len(response.content) == 8 * 1024 * 1024
        assert retries == 0
    client.close()


def test_interrupted_response_stream_is_retried(tmp_path, monkeypatch):
    monkeypatch.setattr(
        school_fetcher.EscaleHttpClient, "_sleep_retry", lambda *_: None
    )
    attempts = 0

    class InterruptedStream(httpx.SyncByteStream):
        def __iter__(self):
            yield b"<instituciones>"
            raise httpx.ReadError("connection interrupted")

    def handler(request):
        nonlocal attempts
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        attempts += 1
        if attempts == 1:
            return httpx.Response(200, stream=InterruptedStream())
        return httpx.Response(200, content=_xml([1]))

    fetcher = _fetcher(tmp_path, handler)
    fetcher.run()
    assert attempts == 2
    assert fetcher.pages_retried == 1
    assert fetcher.unique_items_received == 1


def test_redirected_page_is_fetched_with_the_same_size_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(school_fetcher, "MAX_RESPONSE_BYTES", 256)
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        if request.url.path.endswith("/instituciones"):
            return httpx.Response(302, headers={"Location": "/redirected"})
        return httpx.Response(200, content=b"x" * 257)

    fetcher = _fetcher(tmp_path, handler)
    with pytest.raises(RuntimeError, match="supera el límite"):
        fetcher.run()
    assert calls[-1] == "/redirected"
    assert not fetcher.output.exists()


def test_same_origin_redirect_chain_is_allowed(tmp_path):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if request.url.path == "/first":
            return httpx.Response(302, headers={"Location": "/second"})
        if request.url.path == "/second":
            return httpx.Response(
                302, headers={"Location": "https://escale.minedu.gob.pe:443/final"}
            )
        return httpx.Response(200, text="ok")

    fetcher = _fetcher(tmp_path, handler)
    response, retries = fetcher._request(
        fetcher._client, "https://escale.minedu.gob.pe/first", [("a", "1")]
    )
    assert response.text == "ok"
    assert retries == 0
    assert calls == [
        "https://escale.minedu.gob.pe/first?a=1",
        "https://escale.minedu.gob.pe/second",
        "https://escale.minedu.gob.pe/final",
    ]


def test_redirect_loop_stops_at_client_redirect_limit(tmp_path):
    calls = []

    def handler(request):
        calls.append(request.url)
        return httpx.Response(302, headers={"Location": "/loop"})

    with httpx.Client(
        transport=httpx.MockTransport(handler), max_redirects=2
    ) as session:
        fetcher = SchoolFetcher(
            tmp_path / "schools.eduescale-snapshot",
            [SchoolFilters()],
            client=session,
            download_delay=0,
        )
        with pytest.raises(school_fetcher.ResponseFailure, match="Demasiadas"):
            fetcher._request(session, "https://escale.minedu.gob.pe/loop")
    assert len(calls) == 3


@pytest.mark.parametrize(
    "location",
    [
        "https://other.example/path",
        "//other.example/path",
        "http://escale.minedu.gob.pe/path",
        "https://escale.minedu.gob.pe:8443/path",
        "https://user:password@escale.minedu.gob.pe/path",
    ],
)
def test_cross_origin_redirect_is_rejected_without_requesting_destination(
    tmp_path, location
):
    calls = []

    def handler(request):
        calls.append(request.url)
        return httpx.Response(302, headers={"Location": location})

    fetcher = _fetcher(tmp_path, handler)
    with pytest.raises(school_fetcher.ResponseFailure, match="otro origen"):
        fetcher._request(fetcher._client, "https://escale.minedu.gob.pe/first")
    assert len(calls) == 1


def test_page_redirects_share_the_request_budget(tmp_path):
    calls = []

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        calls.append(request.url.path)
        return httpx.Response(302, headers={"Location": f"/redirect-{len(calls)}"})

    fetcher = _fetcher(tmp_path, handler)
    fetcher.output.write_bytes(b"previous")
    with pytest.raises(RuntimeError, match="Extracción incompleta"):
        fetcher.run()
    assert len(calls) == 6
    assert fetcher.output.read_bytes() == b"previous"


@pytest.mark.parametrize("final_valid", [False, True])
def test_http_and_validation_retries_share_the_page_budget(
    tmp_path, monkeypatch, final_valid
):
    monkeypatch.setattr(
        school_fetcher.EscaleHttpClient, "_sleep_retry", lambda *_: None
    )
    calls = []

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        calls.append(request.url)
        if len(calls) % 2:
            return httpx.Response(503)
        if final_valid and len(calls) == 6:
            return httpx.Response(200, content=_xml([1]))
        return httpx.Response(200, content=_xml([]))

    fetcher = _fetcher(tmp_path, handler)
    fetcher.output.write_bytes(b"previous")
    if final_valid:
        fetcher.run()
    else:
        with pytest.raises(RuntimeError, match="Extracción incompleta"):
            fetcher.run()
    assert len(calls) == 6
    assert fetcher.pages_retried == 5
    if final_valid:
        with fetcher.output.open("rb") as stream:
            assert len(list(SnapshotReader(stream).records())) == 1
    else:
        assert fetcher.output.read_bytes() == b"previous"


def test_recovers_from_a_short_page_without_emitting_partial_records(tmp_path, caplog):
    attempts = 0

    def handler(request):
        nonlocal attempts
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        attempts += 1
        return httpx.Response(200, content=_xml([] if attempts == 1 else [1]))

    caplog.set_level(logging.INFO)
    fetcher = _fetcher(tmp_path, handler)
    fetcher.run()
    assert attempts == 2
    assert fetcher.pages_retried == 1
    assert fetcher.items_received == 1
    assert sum('"type":"schools"' in record.message for record in caplog.records) == 1


@pytest.mark.parametrize("failure", ["http", "connection"])
def test_exhausted_network_retries_fail_without_replacing_output(
    tmp_path, monkeypatch, failure
):
    monkeypatch.setattr(
        school_fetcher.EscaleHttpClient, "_sleep_retry", lambda *_: None
    )
    attempts = 0

    def handler(request):
        nonlocal attempts
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        attempts += 1
        if failure == "connection":
            raise httpx.ReadError("interrupted", request=request)
        return httpx.Response(503)

    fetcher = _fetcher(tmp_path, handler)
    fetcher.output.write_bytes(b"previous")
    with pytest.raises(RuntimeError, match="Extracción incompleta"):
        fetcher.run()
    assert attempts == 6
    assert fetcher.pages_retried == 5
    assert fetcher.output.read_bytes() == b"previous"
    assert len(fetcher.failed_pages) == 1
    assert list(tmp_path.glob(".eduescale-dedupe-*.sqlite3")) == []


@pytest.mark.parametrize(
    ("status", "body"), [(500, "1"), (200, "invalid"), (200, "-1")]
)
def test_invalid_count_aborts_without_output(tmp_path, monkeypatch, status, body):
    monkeypatch.setattr(
        school_fetcher.EscaleHttpClient, "_sleep_retry", lambda *_: None
    )

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(status, text=body)

    fetcher = _fetcher(tmp_path, handler)
    with pytest.raises((RuntimeError, ValueError)):
        fetcher.run()
    assert not fetcher.output.exists()
    assert not fetcher.count_received


def test_robots_disallow_prevents_search(tmp_path):
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200, text="User-agent: *\nDisallow: /padron/")

    fetcher = _fetcher(tmp_path, handler)
    with pytest.raises(RuntimeError, match="robots.txt"):
        fetcher.run()
    assert calls == ["/robots.txt"]
    assert not fetcher.output.exists()


def test_robots_disallow_for_count_endpoint_is_enforced(tmp_path):
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(
            200, text="User-agent: *\nDisallow: /padron/*/instituciones/cuenta"
        )

    fetcher = _fetcher(tmp_path, handler)
    with pytest.raises(school_fetcher.RequestFailure, match="robots.txt"):
        fetcher.run()
    assert calls == ["/robots.txt"]


def test_zero_results_creates_valid_empty_database(tmp_path):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        assert request.url.path.endswith("/cuenta")
        return httpx.Response(200, text="0")

    fetcher = _fetcher(tmp_path, handler)
    fetcher.run()
    with fetcher.output.open("rb") as stream:
        assert list(SnapshotReader(stream).records()) == []


def test_deduplication_preserves_management_subtype_and_rejects_nonfinite_values(
    tmp_path,
):
    fetcher = SchoolFetcher(tmp_path / "schools.sqlite3", [SchoolFilters()])
    record = dict.fromkeys(school_fetcher.RECORD_FIELDS)
    record.update(nombre="Colegio", gestion="publica", nivel="primaria", latitud=0.0)
    try:
        assert fetcher._is_new_record({**record, "gestion_dependencia": "A1"})
        assert fetcher._is_new_record({**record, "gestion_dependencia": "A4"})
        assert not fetcher._is_new_record(
            {**record, "gestion_dependencia": "A4", "latitud": -0.0}
        )
        with pytest.raises(ValueError, match="finitos"):
            fetcher._is_new_record({**record, "latitud": float("nan")})
        path = fetcher._seen_store_path
        assert path is not None and path.exists()
    finally:
        fetcher._close_seen_store()
    assert path is not None and not path.exists()


def test_checkpoint_discards_cached_pages_and_redownloads(tmp_path):
    checkpoint_dir = tmp_path / "checkpoint"
    checkpoint = DownloadCheckpoint(checkpoint_dir, "fingerprint")
    checkpoint.set_filter_totals([1])
    checkpoint.save_page(0, 0, _xml([1]))
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path.endswith("/cuenta"):
            return httpx.Response(200, text="1")
        return httpx.Response(200, content=_xml([2]))

    fetcher = _fetcher(
        tmp_path,
        handler,
        checkpoint_dir=checkpoint_dir,
        checkpoint_fingerprint="fingerprint",
    )
    fetcher.run()
    assert checkpoint.cached_page_count == 0
    assert fetcher.resumed_pages == 0
    assert any(path.endswith("/instituciones") for path in calls)
    with fetcher.output.open("rb") as stream:
        records = list(SnapshotReader(stream).records())
    assert records[0].codigo_local == "000002"
