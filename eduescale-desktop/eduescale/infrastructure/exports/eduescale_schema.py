from typing import Any

from pydantic import BaseModel, ConfigDict

ANDROID_FIELDS = (
    "nombre",
    "direccion",
    "localidad",
    "cp",
    "turno",
    "alumnos",
    "secciones",
    "gestion",
    "nivel",
    "codigo_local",
    "longitud",
    "latitud",
)


class EduescaleMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    generado_en: str
    cantidad_colegios: int
    crs: str = "EPSG:4326"
    aplicacion: str = "EduEscale Desktop"
    version_aplicacion: str


class EduescaleSchool(BaseModel):
    model_config = ConfigDict(extra="forbid")

    departamento: str
    provincia: str
    distrito: str
    nombre: Any = None
    direccion: Any = None
    localidad: Any = None
    cp: Any = None
    turno: Any = None
    alumnos: Any = None
    secciones: Any = None
    gestion: Any = None
    nivel: Any = None
    codigo_local: Any = None
    longitud: Any = None
    latitud: Any = None
    gestion_dependencia: Any = None


def school_record(region: str, province: str, district: str, item: dict) -> dict:
    model = EduescaleSchool(
        departamento=region,
        provincia=province,
        distrito=district,
        **{field: item.get(field) for field in ANDROID_FIELDS},
        gestion_dependencia=item.get("gestion_dependencia"),
    )
    record = model.model_dump(exclude={"gestion_dependencia"})
    if model.gestion_dependencia is not None:
        record["gestion_dependencia"] = model.gestion_dependencia
    return record
