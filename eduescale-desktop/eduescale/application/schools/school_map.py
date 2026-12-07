import hashlib
import json
import math
from dataclasses import dataclass, field
from itertools import islice

MAP_RECORD_FIELDS = (
    "nombre",
    "direccion",
    "localidad",
    "cp",
    "turno",
    "alumnos",
    "secciones",
    "longitud",
    "latitud",
    "distrito",
    "provincia",
    "region",
    "gestion",
    "gestion_dependencia",
    "nivel",
    "codigo_local",
)
LEVEL_ORDER = (
    "inicial",
    "primaria",
    "secundaria",
    "basica_alternativa",
    "educacion_especial",
    "superior_pedagogica",
    "superior_artistica",
    "superior_tecnologica",
    "cetpro",
)
LEVEL_GLYPHS = {
    "inicial": "I",
    "primaria": "P",
    "secundaria": "S",
    "basica_alternativa": "BA",
    "educacion_especial": "EE",
    "superior_pedagogica": "SP",
    "superior_artistica": "SA",
    "superior_tecnologica": "ST",
    "cetpro": "C",
}


def _text(record: dict[str, object], key: str) -> str:
    value = record.get(key)
    return value.strip() if isinstance(value, str) else ""


def _number(value: object) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) else None


def _sum(current: float | None, value: object) -> int | float | None:
    number = _number(value)
    if number is None:
        return current
    return (current or 0) + number


def school_id_for_record(record: dict[str, object]) -> str:
    local_code = _text(record, "codigo_local")
    identity: list[object] = [
        local_code,
        _text(record, "region"),
        _text(record, "provincia"),
        _text(record, "distrito"),
        _text(record, "nombre"),
        _text(record, "gestion"),
    ]
    if not local_code:
        identity.append([record.get(field) for field in MAP_RECORD_FIELDS])
    identity_json = json.dumps(identity, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(identity_json.encode("utf-8")).hexdigest()


def school_coordinates(record: dict[str, object]) -> tuple[float, float] | None:
    longitude = _number(record.get("longitud"))
    latitude = _number(record.get("latitud"))
    if (
        longitude is not None
        and -180 <= longitude <= 180
        and latitude is not None
        and -90 <= latitude <= 90
    ):
        return longitude, latitude
    return None


@dataclass
class _Offer:
    alumnos: int | float | None = None
    secciones: int | float | None = None


@dataclass
class _School:
    school_id: str
    codigo_local: str
    nombre: str
    direccion: str
    localidad: str
    centro_poblado: str
    departamento: str
    provincia: str
    distrito: str
    gestion: str
    gestion_dependencias: set[str] = field(default_factory=set)
    longitud: float | None = None
    latitud: float | None = None
    alumnos: int | float | None = None
    secciones: int | float | None = None
    niveles: list[str] = field(default_factory=list)
    turnos: list[str] = field(default_factory=list)
    oferta: dict[tuple[str, str], _Offer] = field(default_factory=dict)

    def add(self, record: dict[str, object]) -> None:
        level = _text(record, "nivel")
        dependency = _text(record, "gestion_dependencia").upper()
        if dependency:
            self.gestion_dependencias.add(dependency)
        shift = _text(record, "turno")
        if level and level not in self.niveles:
            self.niveles.append(level)
        if shift and shift not in self.turnos:
            self.turnos.append(shift)

        students = _number(record.get("alumnos"))
        sections = _number(record.get("secciones"))
        self.alumnos = _sum(self.alumnos, students)
        self.secciones = _sum(self.secciones, sections)
        if level or shift:
            offer = self.oferta.setdefault((level, shift), _Offer())
            offer.alumnos = _sum(offer.alumnos, students)
            offer.secciones = _sum(offer.secciones, sections)

        coordinates = school_coordinates(record)
        if self.longitud is None and coordinates is not None:
            self.longitud, self.latitud = coordinates

    def details(self) -> dict[str, object]:
        level_order = {level: index for index, level in enumerate(LEVEL_ORDER)}
        offers = [
            {
                "nivel": level,
                "turno": shift,
                "alumnos": offer.alumnos,
                "secciones": offer.secciones,
            }
            for (level, shift), offer in sorted(
                self.oferta.items(),
                key=lambda item: (
                    level_order.get(item[0][0], len(LEVEL_ORDER)),
                    item[0][1],
                ),
            )
        ]
        return {
            "schoolId": self.school_id,
            "codigoLocal": self.codigo_local,
            "nombre": self.nombre,
            "direccion": self.direccion,
            "localidad": self.localidad,
            "centroPoblado": self.centro_poblado,
            "departamento": self.departamento,
            "provincia": self.provincia,
            "distrito": self.distrito,
            "gestion": self.gestion,
            "gestionTipo": _management_type(self.gestion, self.gestion_dependencias),
            "longitud": self.longitud,
            "latitud": self.latitud,
            "alumnos": self.alumnos,
            "secciones": self.secciones,
            "niveles": sorted(
                self.niveles,
                key=lambda level: level_order.get(level, len(LEVEL_ORDER)),
            ),
            "nivelGlifos": " · ".join(
                LEVEL_GLYPHS[level]
                for level in LEVEL_ORDER
                if level in self.niveles and level in LEVEL_GLYPHS
            ),
            "turnos": list(self.turnos),
            "ofertaEducativa": offers,
        }


class SchoolMapAccumulator:
    def __init__(self) -> None:
        self._schools: dict[str, _School] = {}
        self.last_changed: list[dict[str, object]] = []

    def clear(self) -> None:
        self._schools.clear()
        self.last_changed = []

    def school_details(self, school_id: str) -> dict[str, object] | None:
        school = self._schools.get(school_id)
        return school.details() if school is not None else None

    def list_schools(self, offset: int, limit: int) -> list[dict[str, object]]:
        return [
            school.details()
            for school in islice(self._schools.values(), offset, offset + limit)
        ]

    def add_batch(
        self,
        records: list[dict[str, object]],
    ) -> list[dict[str, object]]:
        changed: dict[str, _School] = {}
        for record in records:
            local_code = _text(record, "codigo_local")
            school_id = school_id_for_record(record)
            school = self._schools.get(school_id)
            if school is None:
                school = _School(
                    school_id=school_id,
                    codigo_local=local_code,
                    nombre=_text(record, "nombre"),
                    direccion=_text(record, "direccion"),
                    localidad=_text(record, "localidad"),
                    centro_poblado=_text(record, "cp"),
                    departamento=_text(record, "region"),
                    provincia=_text(record, "provincia"),
                    distrito=_text(record, "distrito"),
                    gestion=_text(record, "gestion"),
                )
                self._schools[school_id] = school
            school.add(record)
            changed[school_id] = school

        details = [school.details() for school in changed.values()]
        self.last_changed = details
        return [
            item
            for item in details
            if item["longitud"] is not None and item["latitud"] is not None
        ]


class SchoolMapState:
    def __init__(self) -> None:
        self._accumulator = SchoolMapAccumulator()
        self._details: dict[str, dict[str, object]] = {}
        self._points_sent: set[str] = set()

    def clear(self) -> None:
        self._accumulator.clear()
        self._details.clear()
        self._points_sent.clear()

    def details(self, school_id: str) -> dict[str, object] | None:
        details = self._details.get(school_id)
        return details.copy() if details is not None else None

    def school_details(self, school_id: str) -> dict[str, object] | None:
        return self._accumulator.school_details(school_id)

    def list_schools(self, offset: int, limit: int) -> list[dict[str, object]]:
        return self._accumulator.list_schools(offset, limit)

    @property
    def changed_schools(self) -> list[dict[str, object]]:
        return self._accumulator.last_changed

    def add_batch(self, records: list[dict[str, object]]) -> list[dict[str, object]]:
        new_points = []
        for details in self._accumulator.add_batch(records):
            school_id = str(details["schoolId"])
            self._details[school_id] = details
            if school_id in self._points_sent:
                continue
            self._points_sent.add(school_id)
            new_points.append(
                {
                    "schoolId": school_id,
                    "nombre": details["nombre"],
                    "longitud": details["longitud"],
                    "latitud": details["latitud"],
                }
            )
        return new_points


def _management_type(gestion: str, dependencies: set[str]) -> str:
    if gestion == "privada":
        return "privada"
    if gestion != "publica":
        return "desconocida"
    has_direct = bool(dependencies.intersection({"A1", "A2", "A3"}))
    has_parish = "A4" in dependencies
    if has_direct and has_parish:
        return "mixta"
    if has_parish:
        return "parroquial"
    return "publica" if has_direct else "desconocida"
