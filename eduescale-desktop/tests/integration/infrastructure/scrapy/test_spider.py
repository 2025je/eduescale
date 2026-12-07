import asyncio
import json
import logging

import pytest
import scrapy
from scrapy.exceptions import CloseSpider
from scrapy.http import Response, TextResponse
from twisted.python.failure import Failure

from eduescale.infrastructure.persistence.download_checkpoints import DownloadCheckpoint
from eduescale.infrastructure.scrapy.spiders.schools import (
    PAGE_VALIDATION_RETRIES,
    RECORD_FIELDS,
    SchoolsSpider,
)


class TestSchoolsSpiderPage:
    def test_keeps_records_with_distinct_management_subtypes(self):
        spider = SchoolsSpider(output="unused.xlsx")
        try:
            record = dict.fromkeys(RECORD_FIELDS)
            record.update(nombre="Colegio", gestion="publica", nivel="primaria")
            assert spider._is_new_record({**record, "gestion_dependencia": "A1"})
            assert spider._is_new_record({**record, "gestion_dependencia": "A4"})
            assert not spider._is_new_record({**record, "gestion_dependencia": "A4"})
        finally:
            spider.closed("finished")

    def test_emits_unique_records_as_a_live_school_batch(self, caplog):
        caplog.set_level(logging.INFO)
        spider = SchoolsSpider(output="unused.xlsx")
        spider.expected_total = 2
        request = scrapy.Request(
            "https://escale.minedu.gob.pe/padron/rest/instituciones?start=0",
            meta={
                "filter_index": 0,
                "filter_total": 2,
                "offset": 0,
                "validation_retry_times": 0,
            },
        )
        response = Response(
            request.url,
            request=request,
            body=(
                b"<instituciones>"
                b"<items><cenEdu>Colegio Ejemplo</cenEdu><codlocal>000123</codlocal>"
                b"<nivelModalidad><idCodigo>B0</idCodigo><valor>Primaria</valor>"
                b"</nivelModalidad><nlongIE>-77</nlongIE><nlatIE>-12</nlatIE></items>"
                b"<items><cenEdu>Colegio Ejemplo</cenEdu><codlocal>000123</codlocal>"
                b"<nivelModalidad><idCodigo>B0</idCodigo><valor>Primaria</valor>"
                b"</nivelModalidad><nlongIE>-77</nlongIE><nlatIE>-12</nlatIE></items>"
                b"</instituciones>"
            ),
        )

        try:
            output = list(spider.parse_page(response))

            assert len(output) == 1
            batch_message = next(
                record.getMessage()
                for record in caplog.records
                if "SCRAPE_SCHOOLS=" in record.getMessage()
            )
            batch = json.loads(batch_message.split("SCRAPE_SCHOOLS=", 1)[1])
            assert len(batch) == 1
            assert batch[0]["codigo_local"] == "000123"
        finally:
            spider.closed("finished")

    def test_redownloads_cached_pages_when_total_is_unchanged(self, tmp_path):
        checkpoint_dir = tmp_path / "download-checkpoint"
        count_url = "https://escale.minedu.gob.pe/padron/rest/instituciones/cuenta"
        page_body = b"""<instituciones><items>
            <cenEdu>Colegio reanudado</cenEdu>
            <dirCen>Direccion</dirCen><localidad>Localidad</localidad>
            <cenPob>Centro Poblado</cenPob>
            <turno><valor>Manana</valor></turno>
            <estadistica><talumno>10</talumno><tseccion>1</tseccion></estadistica>
            <nlongIE>-77</nlongIE><nlatIE>-12</nlatIE>
            <nivelModalidad><idCodigo>B0</idCodigo><valor>Primaria</valor></nivelModalidad>
        </items></instituciones>"""

        checkpoint = DownloadCheckpoint(checkpoint_dir, "full-database")
        checkpoint.set_filter_totals([1])
        checkpoint.save_page(0, 0, page_body)
        count_request = scrapy.Request(count_url, meta={"filter_index": 0})
        count_response = TextResponse(
            count_url,
            request=count_request,
            body=b"1",
            encoding="utf-8",
        )
        resumed_spider = SchoolsSpider(
            output=str(tmp_path / "offline.sqlite3"),
            checkpoint_dir=str(checkpoint_dir),
            checkpoint_fingerprint="full-database",
        )
        resumed_output = list(resumed_spider.parse_count(count_response))

        assert len(resumed_output) == 1
        assert isinstance(resumed_output[0], scrapy.Request)
        assert checkpoint.cached_page_count == 0
        updated_page = Response(
            resumed_output[0].url,
            request=resumed_output[0],
            body=page_body.replace(b"Colegio reanudado", b"Colegio actualizado"),
        )
        records = list(resumed_spider.parse_page(updated_page))
        assert records[0]["nombre"] == "Colegio actualizado"
        assert checkpoint.cached_page_count == 0
        assert resumed_spider.resumed_pages == 0
        assert resumed_spider.pages_received == 1
        assert resumed_spider.items_received == 1
        resumed_spider.closed("finished")

    def test_removes_identical_filter_sets_before_querying(self):
        spider = SchoolsSpider(
            output="unused.xlsx",
            filters_json=json.dumps(
                [
                    {
                        "region_code": "01",
                        "management": "publica,privada",
                        "level": "primaria,cetpro",
                    },
                    {
                        "region_code": "01",
                        "management": "privada,publica",
                        "level": "cetpro,primaria",
                    },
                ]
            ),
        )

        assert len(spider.filters) == 1

    def test_waits_for_all_counts_then_schedules_each_filter(self):
        spider = SchoolsSpider(
            output="unused.xlsx",
            filters_json=json.dumps(
                [
                    {
                        "region_code": "01",
                        "management": "publica",
                        "level": "primaria",
                    },
                    {
                        "region_code": "02",
                        "management": "privada",
                        "level": "primaria",
                    },
                ]
            ),
        )

        first_request = scrapy.Request(
            "https://escale.minedu.gob.pe/padron/rest/instituciones/cuenta",
            meta={"filter_index": 0},
        )
        second_request = scrapy.Request(
            "https://escale.minedu.gob.pe/padron/rest/instituciones/cuenta",
            meta={"filter_index": 1},
        )
        first_response = TextResponse(
            first_request.url, request=first_request, body=b"1", encoding="utf-8"
        )
        second_response = TextResponse(
            second_request.url, request=second_request, body=b"2", encoding="utf-8"
        )

        assert list(spider.parse_count(first_response)) == []
        page_requests = list(spider.parse_count(second_response))

        assert spider.expected_total == 3
        assert len(page_requests) == 2
        assert "ubigeo=01" in page_requests[0].url
        assert "ubigeo=02" in page_requests[1].url
        assert [request.meta["filter_total"] for request in page_requests] == [1, 2]

    def test_short_page_is_retried_without_yielding_partial_records(self):
        spider = SchoolsSpider(output="unused.xlsx")
        spider.expected_total = 100
        spider.filter_totals[0] = 100
        request = scrapy.Request(
            "https://escale.minedu.gob.pe/padron/rest/instituciones?start=0",
            meta={
                "filter_index": 0,
                "filter_total": 100,
                "offset": 0,
                "validation_retry_times": 0,
            },
        )
        records = "<items><cenEdu>Colegio</cenEdu></items>" * 49
        response = Response(
            request.url,
            request=request,
            body=f"<instituciones>{records}</instituciones>".encode(),
        )

        output = list(spider.parse_page(response))

        assert len(output) == 1
        assert isinstance(output[0], scrapy.Request)
        assert output[0].dont_filter
        assert output[0].meta["validation_retry_times"] == 1
        assert spider.items_received == 0
        assert spider.pages_received == 0

    def test_accepts_initial_level_in_full_download(self):
        spider = SchoolsSpider(output="unused.sqlite3")
        spider.expected_total = 2
        request = scrapy.Request(
            "https://escale.minedu.gob.pe/padron/rest/instituciones?start=0",
            meta={
                "filter_index": 0,
                "filter_total": 2,
                "offset": 0,
                "validation_retry_times": 0,
            },
        )
        response = Response(
            request.url,
            request=request,
            body=(
                b"<instituciones>"
                b"<items><cenEdu>Primaria</cenEdu><nivelModalidad>"
                b"<idCodigo>B0</idCodigo><valor>Primaria</valor>"
                b"</nivelModalidad></items>"
                b"<items><cenEdu>Inicial</cenEdu><nivelModalidad>"
                b"<idCodigo>A2</idCodigo><valor>Inicial - Jardin</valor>"
                b"</nivelModalidad></items>"
                b"</instituciones>"
            ),
        )

        try:
            output = list(spider.parse_page(response))

            assert len(output) == 2
            assert spider.items_received == 2
            assert spider.pages_received == 1
            assert spider.unique_items_received == 2
        finally:
            spider.closed("finished")

    def test_invalid_numeric_field_retries_page(self):
        spider = SchoolsSpider(output="unused.xlsx")
        request = scrapy.Request(
            "https://escale.minedu.gob.pe/padron/rest/instituciones?start=0",
            meta={
                "filter_index": 0,
                "filter_total": 1,
                "offset": 0,
                "validation_retry_times": 0,
            },
        )
        response = Response(
            request.url,
            request=request,
            body=(
                b"<instituciones><items><cenEdu>Colegio</cenEdu>"
                b"<nivelModalidad><idCodigo>B0</idCodigo>"
                b"<valor>Primaria</valor></nivelModalidad>"
                b"<estadistica><talumno>no-numero</talumno></estadistica>"
                b"</items></instituciones>"
            ),
        )

        output = list(spider.parse_page(response))

        assert len(output) == 1
        assert isinstance(output[0], scrapy.Request)
        assert output[0].meta["validation_retry_times"] == 1
        assert spider.items_received == 0
        assert spider.pages_received == 0

    def test_deduplicates_records_across_filter_sets(self):
        spider = SchoolsSpider(
            output="unused.xlsx",
            filters_json=json.dumps([{}, {}]),
        )
        spider.expected_total = 2
        spider.filter_totals = [1, 1]
        xml = b"""<instituciones><items>
            <cenEdu>Colegio Ejemplo</cenEdu>
            <dirCen>Direccion</dirCen>
            <localidad>Localidad</localidad>
            <cenPob>Centro Poblado</cenPob>
            <turno><valor>Manana</valor></turno>
            <estadistica><talumno>10</talumno><tseccion>1</tseccion></estadistica>
            <nlongIE>-77</nlongIE><nlatIE>-12</nlatIE>
            <nivelModalidad><idCodigo>B0</idCodigo><valor>Primaria</valor></nivelModalidad>
        </items></instituciones>"""

        outputs = []
        for filter_index in range(2):
            request = scrapy.Request(
                "https://escale.minedu.gob.pe/padron/rest/instituciones",
                meta={
                    "filter_index": filter_index,
                    "filter_total": 1,
                    "offset": 0,
                    "validation_retry_times": 0,
                },
            )
            response = Response(request.url, request=request, body=xml)
            outputs.extend(spider.parse_page(response))

        try:
            assert len(outputs) == 1
            assert spider.items_received == 2
            assert spider.unique_items_received == 1
        finally:
            spider.closed("finished")

    def test_disk_deduplication_matches_tuple_equality_and_cleans_up(self):
        spider = SchoolsSpider(output="unused.xlsx")
        base_record = {
            "nombre": "Colegio Ñ",
            "direccion": "Av. Principal",
            "localidad": "Localidad",
            "cp": "Centro poblado",
            "turno": "Mañana",
            "alumnos": 10,
            "secciones": 1,
            "longitud": 0.0,
            "latitud": -0.0,
            "distrito": "Distrito",
            "provincia": "Provincia",
            "region": "Región",
            "gestion": "publica",
            "gestion_dependencia": "A1",
            "nivel": "secundaria",
            "codigo_local": "000123",
        }
        changed_records = []
        for field in RECORD_FIELDS:
            value = base_record[field]
            if isinstance(value, str):
                changed_value = f"{value} 2"
            elif isinstance(value, float):
                changed_value = value + 1.0
            else:
                changed_value = value + 1
            changed_records.append({**base_record, field: changed_value})
        records = [
            base_record,
            base_record.copy(),
            *changed_records,
            {**base_record, "longitud": -0.0},
            {**base_record, "alumnos": None},
        ]
        reference = set()
        expected = []
        for record in records:
            key = tuple(record[field] for field in RECORD_FIELDS)
            expected.append(key not in reference)
            reference.add(key)

        actual = [spider._is_new_record(record) for record in records]
        store_path = spider._seen_store_path

        try:
            assert (
                actual
                == expected
                == ([True, False] + [True] * len(RECORD_FIELDS) + [False, True])
            )
            assert store_path is not None
            assert store_path.exists()
        finally:
            spider.closed("finished")

        assert store_path is not None
        assert not store_path.exists()


def test_spider_starts_one_count_request_per_unique_filter():
    spider = SchoolsSpider(
        output="unused.xlsx",
        filters_json=json.dumps([{"region_code": "01"}, {"region_code": "02"}]),
    )

    async def collect():
        return [request async for request in spider.start()]

    requests = asyncio.run(collect())
    assert len(requests) == 2
    assert [request.meta["filter_index"] for request in requests] == [0, 1]
    assert all("/instituciones/cuenta?" in request.url for request in requests)


@pytest.mark.parametrize(
    ("status", "body"), [(500, b"1"), (200, b"invalid"), (200, b"-1")]
)
def test_invalid_count_stops_spider(status, body):
    spider = SchoolsSpider(output="unused.xlsx")
    request = scrapy.Request("https://example.test/count", meta={"filter_index": 0})
    response = TextResponse(
        request.url, request=request, status=status, body=body, encoding="utf-8"
    )
    with pytest.raises(CloseSpider):
        list(spider.parse_count(response))
    assert not spider.count_received


def test_count_refuses_excel_overflow_but_allows_database(mocker):
    mocker.patch(
        "eduescale.infrastructure.scrapy.spiders.schools.EXCEL_MAX_DATA_ROWS", 1
    )
    request = scrapy.Request("https://example.test/count", meta={"filter_index": 0})
    response = TextResponse(request.url, request=request, body=b"2", encoding="utf-8")
    with pytest.raises(CloseSpider) as error:
        list(SchoolsSpider(output="unused.xlsx").parse_count(response))
    assert "límite de filas" in error.value.reason
    pages = list(SchoolsSpider(output="unused.sqlite3").parse_count(response))
    assert len(pages) == 1


def test_failed_page_and_exhausted_validation_retries_are_recorded(tmp_path):
    spider = SchoolsSpider(
        output="unused.xlsx",
        checkpoint_dir=str(tmp_path / "checkpoint"),
        checkpoint_fingerprint="filter",
    )
    request = scrapy.Request(
        "https://example.test/page",
        meta={"filter_index": 0, "filter_total": 1, "offset": 0, "retry_times": 2},
    )
    failure = Failure(OSError("network unavailable"))
    failure.request = request
    spider.page_request_failed(failure)
    assert spider.failed_pages[(0, 0)] == "network unavailable"
    assert spider.pages_retried == 2

    exhausted = request.replace(
        meta={
            **request.meta,
            "offset": 50,
            "validation_retry_times": PAGE_VALIDATION_RETRIES,
        }
    )
    response = Response(exhausted.url, request=exhausted, body=b"invalid xml")
    assert list(spider.parse_page(response)) == []
    assert "XML no válido" in spider.failed_pages[(0, 50)]
    spider.closed("finished")
    manifest = json.loads(
        (tmp_path / "checkpoint" / "manifest.json").read_text(encoding="utf-8")
    )
    assert len(manifest["last_failures"]) == 2
    assert "network unavailable" in manifest["last_failures"][0]
    assert "XML no válido" in manifest["last_failures"][1]


def test_page_http_error_does_not_yield_records():
    spider = SchoolsSpider(output="unused.xlsx")
    request = scrapy.Request(
        "https://example.test/page",
        meta={"filter_index": 0, "filter_total": 1, "offset": 0},
    )
    assert (
        list(spider.parse_page(Response(request.url, status=503, request=request)))
        == []
    )
    assert spider.failed_pages[(0, 0)] == "ESCALE respondió con HTTP 503."
    assert spider.items_received == 0


def test_deduplication_rejects_nonfinite_numbers():
    spider = SchoolsSpider(output="unused.xlsx")
    record = dict.fromkeys(RECORD_FIELDS)
    record["latitud"] = float("nan")
    with pytest.raises(ValueError, match="finitos"):
        spider._is_new_record(record)
