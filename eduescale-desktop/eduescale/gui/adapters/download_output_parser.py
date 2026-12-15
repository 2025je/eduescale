from dataclasses import dataclass
from typing import TypeAlias

from eduescale_contracts.events import (
    EVENT_MARKER,
    CompletedEvent,
    EventError,
    FailedEvent,
    ProgressEvent,
    SchoolBatchEvent,
    TotalEvent,
    decode_event,
)

from eduescale.gui.services.progress import ProgressMetrics


@dataclass(frozen=True)
class DownloadTotal:
    total: int


@dataclass(frozen=True)
class SchoolBatch:
    schools: list[dict[str, object]]


DownloadOutputEvent: TypeAlias = (
    DownloadTotal | SchoolBatch | ProgressMetrics | CompletedEvent | FailedEvent | None
)


class DownloadOutputParseError(ValueError):
    pass


class DownloadOutputParser:
    def parse_line(self, line: str) -> DownloadOutputEvent:
        if EVENT_MARKER in line:
            try:
                event = decode_event(line.split(EVENT_MARKER, 1)[1])
            except EventError as error:
                raise DownloadOutputParseError(str(error)) from error
            if isinstance(event, SchoolBatchEvent):
                return SchoolBatch(
                    [record.model_dump(mode="json") for record in event.schools]
                )
            if isinstance(event, TotalEvent):
                return DownloadTotal(event.total)
            if isinstance(event, ProgressEvent):
                return ProgressMetrics(
                    received=event.received,
                    total=event.total,
                    unique=event.unique,
                    pages=event.pages,
                    failed=event.failed,
                    resumed=event.resumed,
                    retried=event.retried,
                    accepted=event.accepted,
                )
            return event
        return None
