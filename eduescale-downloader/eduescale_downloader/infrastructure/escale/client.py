import math
import unicodedata
from xml.etree import ElementTree

import httpx
from defusedxml import ElementTree as SafeElementTree
from eduescale_contracts.schools import (
    SchoolFilters,
    SchoolLevel,
    SchoolManagement,
    SchoolManagementFilter,
    SchoolRecord,
)
from pydantic import ConfigDict, ValidationInfo, field_validator
from pydantic_xml import BaseXmlModel, element, wrapped

from eduescale_downloader.infrastructure.http_client import (
    MAX_RESPONSE_BYTES,
    EscaleHttpClient,
    ResponseFailure,
    ResponseTooLargeError,
    ResponseTooLargeFailure,
)

API_URL = "https://escale.minedu.gob.pe/padron/rest"
REQUEST_TIMEOUT = 30
HTTP_RETRIES = 3
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


MANAGEMENT_CODES: dict[SchoolManagementFilter, tuple[str, ...]] = {
    "publica": ("A1", "A2", "A3", "A4"),
    "publica_directa": ("A1", "A2", "A3"),
    "publica_convenio": ("A4",),
    "privada": ("B1", "B2", "B3", "B4", "B5", "B6"),
}
LEVEL_CODES: dict[SchoolLevel, tuple[str, ...]] = {
    "inicial": ("A1", "A2", "A3", "A5"),
    "primaria": ("B0",),
    "secundaria": ("F0",),
    "basica_alternativa": ("D0", "D1", "D2"),
    "educacion_especial": ("E0", "E1", "E2"),
    "superior_pedagogica": ("K0", "P0"),
    "superior_artistica": ("M0",),
    "superior_tecnologica": ("T0", "S0"),
    "cetpro": ("L0", "L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9"),
}


def _get_xml(
    path: str,
    params: list[tuple[str, str]] | dict[str, str] | None = None,
) -> ElementTree.Element:
    network = EscaleHttpClient(
        retries=HTTP_RETRIES,
        retry_statuses=RETRY_STATUSES,
        user_agent="eduescale/0.1",
        max_response_bytes=MAX_RESPONSE_BYTES,
        first_retry_immediate=True,
    )
    with httpx.Client(timeout=REQUEST_TIMEOUT, max_redirects=30) as session:
        try:
            response, _ = network.get(session, f"{API_URL}/{path}", params)
        except ResponseTooLargeFailure as error:
            raise ResponseTooLargeError(MAX_RESPONSE_BYTES) from error
        except ResponseFailure as error:
            raise ValueError(str(error)) from error
        if response.status_code >= 400:
            response.raise_for_status()
        return SafeElementTree.fromstring(response.content)


def _locations(
    path: str,
    params: list[tuple[str, str]] | dict[str, str] | None,
    item_tag: str,
    code_tag: str,
    name_tag: str,
) -> list[tuple[str, str]]:
    root = _get_xml(path, params)
    return [
        (
            item.findtext(code_tag, default="").strip(),
            item.findtext(name_tag, default="").strip(),
        )
        for item in root.findall(f"./{item_tag}")
        if item.findtext(code_tag, default="").strip()
    ]


def fetch_regions() -> list[tuple[str, str]]:
    return _locations("regiones", None, "region", "idRegion", "nombreRegion")


def fetch_provinces(region_code: str) -> list[tuple[str, str]]:
    return _locations(
        "provincias",
        {"idRegion": region_code},
        "provincia",
        "idProvincia",
        "nombreProvincia",
    )


def fetch_districts(province_code: str) -> list[tuple[str, str]]:
    return _locations(
        "distritos",
        {"idProvincia": province_code},
        "distrito",
        "idDistrito",
        "nombreDistrito",
    )


def build_search_params(
    filters: SchoolFilters, offset: int = 0
) -> list[tuple[str, str]]:
    ubigeo = filters.district_code or filters.province_code or filters.region_code
    params = [("start", str(offset)), ("estados", "1")]
    if ubigeo:
        params.append(("ubigeo", ubigeo))
    params.extend(
        ("gestiones", code)
        for code in _selection_codes(filters.management, MANAGEMENT_CODES)
    )
    params.extend(
        ("niveles", code) for code in _selection_codes(filters.level, LEVEL_CODES)
    )
    return params


def _selection_codes(selection, code_mapping):
    return tuple(
        dict.fromkeys(
            code for value in selection for code in code_mapping.get(value, ())
        )
    )


def _text(element: ElementTree.Element, path: str) -> str:
    value = element.findtext(path, default="")
    return value.strip()


def _parse_float(value: str, path: str) -> float | None:
    value = value.strip()
    if not value:
        return None
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{path} debe ser un número finito.")
    return number


def _float(element: ElementTree.Element, path: str) -> float | None:
    return _parse_float(_text(element, path), path)


def _normalized_label(value: str) -> str:
    return (
        unicodedata.normalize("NFKD", value)
        .encode("ascii", "ignore")
        .decode("ascii")
        .casefold()
    )


def _management(value: str) -> SchoolManagement | None:
    normalized = _normalized_label(value)
    if "public" in normalized:
        return "publica"
    if "privad" in normalized:
        return "privada"
    return None


def _level(
    value: str,
    code: str = "",
) -> SchoolLevel | None:
    normalized_code = code.strip().upper()
    for level, codes in LEVEL_CODES.items():
        if normalized_code in codes:
            return level
    normalized = _normalized_label(value)
    if "basica alternativa" in normalized:
        return "basica_alternativa"
    if "especial" in normalized:
        return "educacion_especial"
    if "pedagogica" in normalized:
        return "superior_pedagogica"
    if "artistica" in normalized:
        return "superior_artistica"
    if "tecnologica" in normalized:
        return "superior_tecnologica"
    if "cetpro" in normalized or "tecnico productiva" in normalized:
        return "cetpro"
    for level in ("inicial", "primaria", "secundaria"):
        if level in normalized:
            return level
    return None


class _EscaleSchoolXml(BaseXmlModel, tag="items", search_mode="unordered"):
    model_config = ConfigDict(str_strip_whitespace=True)

    nombre: str = element(tag="cenEdu", default="")
    direccion: str = element(tag="dirCen", default="")
    localidad: str = element(tag="localidad", default="")
    cp: str = element(tag="cenPob", default="")
    turno: str = wrapped("turno", element(tag="valor", default=""))
    longitud: float | None = element(tag="nlongIE", default=None)
    latitud: float | None = element(tag="nlatIE", default=None)
    alumnos: int | None = wrapped("estadistica", element(tag="talumno", default=None))
    secciones: int | None = wrapped(
        "estadistica", element(tag="tseccion", default=None)
    )
    distrito: str = wrapped("distrito", element(tag="nombreDistrito", default=""))
    provincia: str = wrapped(
        "distrito/provincia", element(tag="nombreProvincia", default="")
    )
    region: str = wrapped(
        "distrito/provincia/region", element(tag="nombreRegion", default="")
    )
    gestion: str = element(tag="gestion", default="")
    gestion_dependencia: str = wrapped(
        "gestionDependencia", element(tag="idCodigo", default="")
    )
    codigo_local: str = element(tag="codlocal", default="")

    @field_validator("longitud", "latitud", mode="before")
    @classmethod
    def parse_coordinates(cls, value: object, info: ValidationInfo) -> object:
        if isinstance(value, str):
            name = "nlongIE" if info.field_name == "longitud" else "nlatIE"
            return _parse_float(value, name)
        return value

    @field_validator("alumnos", "secciones", mode="before")
    @classmethod
    def integer_counts(cls, value: object) -> object:
        if isinstance(value, str):
            return int(value.strip()) if value.strip() else None
        return value


def parse_institutions(xml: bytes) -> list[dict[str, object]]:
    _, records = parse_institutions_page(xml)
    return records


def parse_institutions_page(xml: bytes) -> tuple[int, list[dict[str, object]]]:
    root = SafeElementTree.fromstring(xml)
    items = root.findall("./items")
    records: list[dict[str, object]] = []
    for item in items:
        nivel = _level(
            _text(item, "nivelModalidad/valor") or _text(item, "nivelModalidad"),
            _text(item, "nivelModalidad/idCodigo"),
        )
        if nivel is None:
            _float(item, "nlongIE")
            _float(item, "nlatIE")
            continue
        # Reparse only the tree sanitized by defusedxml, regardless of XML backend.
        school = _EscaleSchoolXml.from_xml(
            ElementTree.tostring(item, encoding="utf-8"), empty_as_string=True
        )
        values = school.model_dump()
        values.update(
            distrito=school.distrito or "Distrito no identificado",
            provincia=school.provincia or "Provincia no identificada",
            region=school.region or "Departamento no identificado",
            gestion=_management(school.gestion),
            gestion_dependencia=school.gestion_dependencia or None,
            nivel=nivel,
        )
        record = SchoolRecord.model_validate(values)
        records.append(record.model_dump())
    return len(items), records
