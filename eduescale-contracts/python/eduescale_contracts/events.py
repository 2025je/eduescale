from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    TypeAdapter,
    ValidationError,
    field_validator,
)

from eduescale_contracts.schools import SchoolRecord, parse_school_record

EVENT_MARKER = "EDUESCALE_EVENT="


class _Event(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[1] = 1

    @field_validator("version", mode="before")
    @classmethod
    def validate_version_type(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("La versión debe ser un entero.")
        return value


class TotalEvent(_Event):
    type: Literal["total"] = "total"
    total: StrictInt = Field(ge=0)


class ProgressEvent(_Event):
    type: Literal["progress"] = "progress"
    received: StrictInt = Field(ge=0)
    total: StrictInt = Field(ge=0)
    accepted: StrictInt = Field(ge=0)
    unique: StrictInt = Field(ge=0)
    pages: StrictInt = Field(ge=0)
    resumed: StrictInt = Field(ge=0)
    retried: StrictInt = Field(ge=0)
    failed: StrictInt = Field(ge=0)


class SchoolBatchEvent(_Event):
    type: Literal["schools"] = "schools"
    schools: list[SchoolRecord]

    @field_validator("schools", mode="before")
    @classmethod
    def validate_records(cls, value: object) -> object:
        if isinstance(value, list):
            return [parse_school_record(record) for record in value]
        return value


class CompletedEvent(_Event):
    type: Literal["completed"] = "completed"


class FailedEvent(_Event):
    type: Literal["failed"] = "failed"
    message: str


DownloadEvent = Annotated[
    TotalEvent | ProgressEvent | SchoolBatchEvent | CompletedEvent | FailedEvent,
    Field(discriminator="type"),
]
_EVENT_ADAPTER = TypeAdapter(DownloadEvent)


class EventError(ValueError):
    pass


def decode_event(data: str) -> DownloadEvent:
    try:
        return _EVENT_ADAPTER.validate_json(data)
    except ValidationError as error:
        raise EventError("El descargador emitió un evento no válido.") from error


def encode_event(event: DownloadEvent) -> str:
    return event.model_dump_json()
