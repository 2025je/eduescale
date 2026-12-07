"""Modelos y esquema de las líneas del snapshot v1."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    TypeAdapter,
    field_validator,
)

from eduescale_contracts.schools import SchoolFilters, SchoolRecord, parse_school_record


class SnapshotHeader(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["header"]
    format: Literal["eduescale-snapshot"]
    version: Literal[1]
    created_at: datetime
    filters: list[SchoolFilters]

    @field_validator("version", mode="before")
    @classmethod
    def validate_version_type(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("La versión debe ser un entero.")
        return value


class SnapshotRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["record"]
    data: SchoolRecord

    @field_validator("data", mode="before")
    @classmethod
    def validate_record(cls, value: object) -> SchoolRecord:
        return parse_school_record(value)


class SnapshotFooter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["footer"]
    source_total: StrictInt = Field(ge=0)
    source_received: StrictInt = Field(ge=0)
    accepted_records: StrictInt = Field(ge=0)
    unique_records: StrictInt = Field(ge=0)
    pages: StrictInt = Field(ge=0)
    retried: StrictInt = Field(ge=0)
    resumed: StrictInt = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def snapshot_line_schema() -> dict[str, Any]:
    line = Annotated[
        SnapshotHeader | SnapshotRecord | SnapshotFooter,
        Field(discriminator="type"),
    ]
    schema = TypeAdapter(line).json_schema(mode="serialization")
    definitions = schema["$defs"]
    for name in (
        "SchoolFilters",
        "SchoolRecord",
        "SnapshotHeader",
        "SnapshotRecord",
        "SnapshotFooter",
    ):
        definition = definitions[name]
        definition["required"] = list(definition["properties"])
    definitions["SchoolRecord"]["additionalProperties"] = False
    definitions["SnapshotHeader"]["properties"]["filters"]["minItems"] = 1
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["title"] = "EduEscale snapshot v1: línea NDJSON"
    return schema
