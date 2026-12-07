import gzip
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from eduescale_contracts.schools import SchoolFilters
from pydantic import ValidationError

from eduescale_downloader.infrastructure.escale import client
from eduescale_downloader.infrastructure.escale.client import (
    build_search_params,
    parse_institutions,
)


class _RetryTestHandler(BaseHTTPRequestHandler):
    attempts = 0
    user_agent = None

    def do_GET(self):
        type(self).attempts += 1
        type(self).user_agent = self.headers.get("User-Agent")
        if type(self).attempts == 1:
            self.send_response(503)
            self.send_header("Retry-After", "0")
            self.end_headers()
            return

        payload = (
            b"<regiones><region><idRegion>15</idRegion>"
            b"<nombreRegion>Lima</nombreRegion></region></regiones>"
        )
        self.send_response(200)
        self.send_header("Content-Type", "application/xml")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        pass


class TestDirectRequestRetries:
    def test_retries_temporary_http_errors_and_honors_retry_after(self, mocker):
        _RetryTestHandler.attempts = 0
        _RetryTestHandler.user_agent = None
        server = ThreadingHTTPServer(("127.0.0.1", 0), _RetryTestHandler)
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        mocker.patch.object(
            client,
            "API_URL",
            f"http://127.0.0.1:{server.server_port}/padron/rest",
        )

        try:
            assert client.fetch_regions() == [("15", "Lima")]
            assert _RetryTestHandler.attempts == 2
            assert _RetryTestHandler.user_agent == "eduescale/0.1"
        finally:
            server.shutdown()
            server.server_close()
            server_thread.join()


def test_location_response_is_streamed_and_stopped_at_the_limit(mocker):
    mocker.patch.object(client, "MAX_RESPONSE_BYTES", 32)
    chunks_read = []
    closed = []

    class OversizedStream(httpx.SyncByteStream):
        def __iter__(self):
            for chunk in (b"a" * 20, b"b" * 20, b"c" * 20):
                chunks_read.append(len(chunk))
                yield chunk

        def close(self):
            closed.append(True)

    session = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, stream=OversizedStream())
        )
    )
    mocker.patch.object(client.httpx, "Client", return_value=session)
    with pytest.raises(client.ResponseTooLargeError, match="supera el límite"):
        client.fetch_regions()
    assert chunks_read == [20, 20]
    assert closed == [True]


def test_location_xml_rejects_entities(mocker):
    session = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                content=(
                    b'<!DOCTYPE regiones [<!ENTITY x "Lima">]>'
                    b"<regiones><region><nombreRegion>&x;</nombreRegion></region></regiones>"
                ),
            )
        )
    )
    mocker.patch.object(client.httpx, "Client", return_value=session)
    with pytest.raises(ValueError, match="EntitiesForbidden"):
        client.fetch_regions()


def test_location_retries_rate_limit_and_preserves_query(mocker):
    delays = mocker.patch.object(client.EscaleHttpClient, "_sleep_retry", autospec=True)
    requests = []

    def handler(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(
            200,
            content=(
                b"<distritos><distrito><idDistrito>150101</idDistrito>"
                b"<nombreDistrito>Lima</nombreDistrito></distrito></distritos>"
            ),
        )

    session = httpx.Client(transport=httpx.MockTransport(handler))
    mocker.patch.object(client.httpx, "Client", return_value=session)
    assert client.fetch_districts("1501") == [("150101", "Lima")]
    assert len(requests) == 2
    assert all(request.url.params["idProvincia"] == "1501" for request in requests)
    assert delays.call_count == 1
    assert delays.call_args.args[1] == 2.0


def test_location_rejects_compressed_response_over_decoded_limit(mocker):
    mocker.patch.object(client, "MAX_RESPONSE_BYTES", 128)
    body = gzip.compress(b"x" * 1000)
    assert len(body) < 128
    session = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                headers={"Content-Encoding": "gzip"},
                stream=httpx.ByteStream(body),
            )
        )
    )
    mocker.patch.object(client.httpx, "Client", return_value=session)
    with pytest.raises(client.ResponseTooLargeError, match="supera el límite"):
        client.fetch_regions()


def test_location_raises_http_error_after_three_retries(mocker):
    mocker.patch.object(client.EscaleHttpClient, "_sleep_retry")
    attempts = []

    def handler(request):
        attempts.append(request)
        return httpx.Response(503)

    session = httpx.Client(transport=httpx.MockTransport(handler))
    mocker.patch.object(client.httpx, "Client", return_value=session)
    with pytest.raises(httpx.HTTPStatusError):
        client.fetch_regions()
    assert len(attempts) == 4


@pytest.mark.parametrize(
    ("status", "headers", "message"),
    [
        (429, {"Retry-After": "31"}, "30 segundos"),
        (302, {"Location": "https://other.example/regions"}, "otro origen"),
    ],
)
def test_location_rejects_long_wait_and_cross_origin_redirect(
    mocker, status, headers, message
):
    calls = []

    def handler(request):
        calls.append(request.url)
        return httpx.Response(status, headers=headers)

    session = httpx.Client(transport=httpx.MockTransport(handler))
    mocker.patch.object(client.httpx, "Client", return_value=session)
    with pytest.raises(ValueError, match=message):
        client.fetch_regions()
    assert len(calls) == 1


class TestBuildSearchParams:
    def test_selects_most_specific_location_and_public_primary(self):
        params = build_search_params(
            SchoolFilters(
                region_code="15",
                province_code="1501",
                district_code="150101",
                management=("publica",),
                level=("primaria",),
            ),
            offset=50,
        )

        assert ("ubigeo", "150101") in params
        assert ("ubigeo", "15") not in params
        assert ("gestiones", "A4") in params
        assert ("niveles", "B0") in params
        assert ("estados", "1") in params
        assert ("start", "50") in params

    def test_private_secondary_filters(self):
        params = build_search_params(
            SchoolFilters(management=("privada",), level=("secundaria",))
        )

        assert [value for key, value in params if key == "gestiones"] == [
            "B1",
            "B2",
            "B3",
            "B4",
            "B5",
            "B6",
        ]
        assert [value for key, value in params if key == "niveles"] == ["F0"]

    def test_all_management_and_levels_omit_category_filters(self):
        params = build_search_params(SchoolFilters())

        assert not any(key in {"gestiones", "niveles"} for key, _ in params)

    def test_selected_management_and_multiple_levels_add_all_codes(self):
        params = build_search_params(
            SchoolFilters(
                management=("publica",),
                level=("primaria", "cetpro"),
            )
        )

        assert [value for key, value in params if key == "gestiones"] == [
            "A1",
            "A2",
            "A3",
            "A4",
        ]
        assert [value for key, value in params if key == "niveles"] == [
            "B0",
            *(f"L{i}" for i in range(10)),
        ]

    def test_all_checkbox_values_send_all_selected_codes(self):
        params = build_search_params(
            SchoolFilters(
                management=("publica", "privada"),
                level=("primaria", "secundaria", "cetpro"),
            )
        )

        assert [value for key, value in params if key == "gestiones"] == [
            "A1",
            "A2",
            "A3",
            "A4",
            "B1",
            "B2",
            "B3",
            "B4",
            "B5",
            "B6",
        ]
        assert [value for key, value in params if key == "niveles"] == [
            "B0",
            "F0",
            *(f"L{i}" for i in range(10)),
        ]

    def test_pydantic_normalizes_comma_separated_selections(self):
        filters = SchoolFilters.model_validate(
            {
                "management": "publica, privada,publica",
                "level": "primaria,cetpro",
            }
        )

        assert filters.management == ("publica", "privada")
        assert filters.level == ("primaria", "cetpro")

    def test_pydantic_rejects_unknown_filter_values(self):
        with pytest.raises(ValidationError):
            SchoolFilters(management=("mixta",))

        with pytest.raises(ValidationError):
            SchoolFilters(level=("desconocido",))

    @pytest.mark.parametrize(
        ("level", "codes"),
        [
            ("inicial", ["A1", "A2", "A3", "A5"]),
            ("primaria", ["B0"]),
            ("secundaria", ["F0"]),
            ("basica_alternativa", ["D0", "D1", "D2"]),
            ("educacion_especial", ["E0", "E1", "E2"]),
            ("superior_pedagogica", ["K0", "P0"]),
            ("superior_artistica", ["M0"]),
            ("superior_tecnologica", ["T0", "S0"]),
            ("cetpro", [f"L{i}" for i in range(10)]),
        ],
    )
    def test_all_escale_level_codes(self, level, codes):
        params = build_search_params(SchoolFilters(level=(level,)))
        assert [value for key, value in params if key == "niveles"] == codes
        for code in codes:
            xml = f"<instituciones><items><nivelModalidad><idCodigo>{code}</idCodigo></nivelModalidad></items></instituciones>".encode()
            assert parse_institutions(xml)[0]["nivel"] == level

    @pytest.mark.parametrize(
        ("management", "codes"),
        [
            ("publica_directa", ["A1", "A2", "A3"]),
            ("publica_convenio", ["A4"]),
            ("privada", ["B1", "B2", "B3", "B4", "B5", "B6"]),
        ],
    )
    def test_management_codes(self, management, codes):
        params = build_search_params(SchoolFilters(management=(management,)))
        assert [value for key, value in params if key == "gestiones"] == codes


class TestParseInstitutions:
    def test_reads_school_and_location_fields(self):
        xml = """<instituciones><items>
            <cenEdu>Colegio Ejemplo</cenEdu>
            <dirCen>Av. Principal 123</dirCen>
            <localidad>Localidad Ejemplo</localidad>
            <cenPob>Centro Poblado Ejemplo</cenPob>
            <turno><valor>Mañana</valor></turno>
            <estadistica><talumno>42</talumno><tseccion>3</tseccion></estadistica>
            <nlongIE>-77.25584</nlongIE><nlatIE>-5.773595</nlatIE>
            <gestion>Pública de gestión directa</gestion>
            <nivelModalidad>
              <idCodigo>B0</idCodigo><orden>0</orden><valor>Primaria</valor>
            </nivelModalidad>
            <codlocal>000123</codlocal>
            <distrito><nombreDistrito>Miraflores</nombreDistrito>
              <provincia><nombreProvincia>Lima</nombreProvincia>
                <region><nombreRegion>Lima</nombreRegion></region>
              </provincia>
            </distrito>
        </items></instituciones>""".encode()

        assert parse_institutions(xml) == [
            {
                "nombre": "Colegio Ejemplo",
                "direccion": "Av. Principal 123",
                "localidad": "Localidad Ejemplo",
                "cp": "Centro Poblado Ejemplo",
                "turno": "Mañana",
                "alumnos": 42,
                "secciones": 3,
                "longitud": -77.25584,
                "latitud": -5.773595,
                "distrito": "Miraflores",
                "provincia": "Lima",
                "region": "Lima",
                "gestion": "publica",
                "gestion_dependencia": None,
                "nivel": "primaria",
                "codigo_local": "000123",
            }
        ]

    @pytest.mark.parametrize(
        ("management", "modality", "expected_management", "expected_level"),
        [
            ("Pública", "B0Primaria", "publica", "primaria"),
            ("Pública", "F0Secundaria", "publica", "secundaria"),
            ("Pública", "Técnico Productiva", "publica", "cetpro"),
        ],
    )
    def test_classifies_school_management_and_level(
        self, management, modality, expected_management, expected_level
    ):
        xml = (
            "<instituciones><items>"
            f"<gestion>{management}</gestion>"
            f"<nivelModalidad>{modality}</nivelModalidad>"
            "</items></instituciones>"
        ).encode()

        record = parse_institutions(xml)[0]

        assert record["gestion"] == expected_management
        assert record["nivel"] == expected_level

    def test_reads_nested_level_and_code_from_escale_xml(self):
        xml = b"""<instituciones><items>
            <nivelModalidad>
              <idCodigo>B0</idCodigo><orden>0</orden><valor>Primaria</valor>
            </nivelModalidad>
        </items></instituciones>"""

        record = parse_institutions(xml)[0]

        assert record["nivel"] == "primaria"

    def test_classifies_level_by_code_when_value_is_missing(self):
        xml = b"""<instituciones><items>
            <nivelModalidad><idCodigo>F0</idCodigo></nivelModalidad>
        </items></instituciones>"""

        record = parse_institutions(xml)[0]

        assert record["nivel"] == "secundaria"

    def test_classifies_cetpro_by_escale_code(self):
        xml = """<instituciones><items>
            <nivelModalidad>
              <idCodigo>L0</idCodigo><valor>Técnico Productiva</valor>
            </nivelModalidad>
        </items></instituciones>""".encode()

        record = parse_institutions(xml)[0]

        assert record["nivel"] == "cetpro"

    def test_reads_initial_level_records(self):
        xml = """<instituciones><items>
            <nivelModalidad>
              <idCodigo>A2</idCodigo><valor>Inicial - Jardín</valor>
            </nivelModalidad>
        </items></instituciones>""".encode()

        assert parse_institutions(xml)[0]["nivel"] == "inicial"

    def test_reads_management_subtype(self):
        xml = b"""<instituciones><items><gestion>Publica de gestion privada</gestion>
            <gestionDependencia><idCodigo>A4</idCodigo></gestionDependencia>
            <nivelModalidad><idCodigo>A2</idCodigo></nivelModalidad>
        </items></instituciones>"""
        record = parse_institutions(xml)[0]
        assert record["gestion"] == "publica"
        assert record["gestion_dependencia"] == "A4"

    def test_reads_reordered_empty_and_nested_fields(self):
        xml = b"""<instituciones><items>
            <distrito><provincia><region><nombreRegion> Lima </nombreRegion></region>
              <nombreProvincia> Lima </nombreProvincia></provincia>
              <nombreDistrito> Miraflores </nombreDistrito></distrito>
            <estadistica><tseccion> 3 </tseccion><talumno> </talumno></estadistica>
            <nlatIE> -12.5 </nlatIE><nlongIE/>
            <nivelModalidad><idCodigo>B0</idCodigo></nivelModalidad>
            <gestionDependencia><idCodigo> A4 </idCodigo></gestionDependencia>
            <gestion> Publica </gestion><cenEdu> Colegio </cenEdu>
        </items></instituciones>"""

        record = parse_institutions(xml)[0]
        assert record["nombre"] == "Colegio"
        assert record["alumnos"] is None
        assert record["secciones"] == 3
        assert record["longitud"] is None
        assert record["latitud"] == -12.5
        assert (record["distrito"], record["provincia"], record["region"]) == (
            "Miraflores",
            "Lima",
            "Lima",
        )
        assert record["gestion_dependencia"] == "A4"

    def test_unknown_level_is_counted_but_invalid_statistics_are_ignored(self):
        xml = b"""<instituciones>
            <items><nivelModalidad>Desconocido</nivelModalidad>
              <estadistica><talumno>no es un entero</talumno></estadistica></items>
            <items><nivelModalidad>Primaria</nivelModalidad></items>
        </instituciones>"""

        total, records = client.parse_institutions_page(xml)
        assert total == 2
        assert [record["nivel"] for record in records] == ["primaria"]

    def test_rejects_non_integer_statistics(self):
        xml = b"""<instituciones><items>
            <nivelModalidad>Primaria</nivelModalidad>
            <estadistica><talumno>1.0</talumno></estadistica>
        </items></instituciones>"""
        with pytest.raises(ValueError):
            parse_institutions(xml)

    def test_reads_unicode_digits_in_coordinates(self):
        xml = (
            "<instituciones><items><nlongIE>\u0661\u0662.\u0665</nlongIE>"
            "<nivelModalidad>Primaria</nivelModalidad></items></instituciones>"
        ).encode()
        assert parse_institutions(xml)[0]["longitud"] == 12.5

    def test_institution_xml_rejects_entities(self):
        xml = (
            b'<!DOCTYPE instituciones [<!ENTITY x "Colegio">]>'
            b"<instituciones><items><cenEdu>&x;</cenEdu>"
            b"<nivelModalidad>Primaria</nivelModalidad></items></instituciones>"
        )
        with pytest.raises(ValueError, match="EntitiesForbidden"):
            parse_institutions(xml)

    @pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
    def test_rejects_non_finite_coordinates(self, value):
        xml = (
            f"<instituciones><items><nlongIE>{value}</nlongIE></items></instituciones>"
        ).encode()

        with pytest.raises(ValueError, match="nlongIE debe ser un número finito"):
            parse_institutions(xml)

    def test_rejects_non_finite_coordinates_for_supported_level(self):
        xml = b"""<instituciones><items><nlatIE>inf</nlatIE>
            <nivelModalidad>Primaria</nivelModalidad></items></instituciones>"""
        with pytest.raises(ValueError, match="nlatIE debe ser un número finito"):
            parse_institutions(xml)
