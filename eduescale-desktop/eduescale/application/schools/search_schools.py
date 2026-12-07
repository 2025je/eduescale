from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Literal, Protocol

from eduescale_contracts.schools import SchoolFilters

from eduescale.domain.offline_search import LocalSearchFilter

SearchSource = Literal["online", "offline"]
SearchOperation = Literal["online_search", "offline_search"]


class OnlineSchoolSearch(Protocol):
    def start(
        self,
        output_path: Path,
        filter_sets: list[SchoolFilters],
        *,
        purpose: Literal["online_search", "database_update"],
    ) -> None: ...


class OfflineSchoolSearch(Protocol):
    def start(self, source_path: Path, filters: list[LocalSearchFilter]) -> None: ...


@dataclass(frozen=True)
class PreparedSchoolSearch:
    operation: SearchOperation
    start: Callable[[], None]


class SearchSchools:
    def __init__(self, online: OnlineSchoolSearch, offline: OfflineSchoolSearch):
        self._online = online
        self._offline = offline

    def prepare(
        self,
        source: SearchSource,
        output_path: Path,
        filter_sets: list[SchoolFilters],
        offline_database_path: Path | None,
        local_filters: list[LocalSearchFilter] | None,
    ) -> PreparedSchoolSearch:
        if source == "offline":
            if offline_database_path is None or local_filters is None:
                raise RuntimeError("La solicitud de búsqueda offline está incompleta.")
            return PreparedSchoolSearch(
                "offline_search",
                partial(self._offline.start, offline_database_path, local_filters),
            )
        if source == "online":
            return PreparedSchoolSearch(
                "online_search",
                partial(
                    self._online.start,
                    output_path,
                    filter_sets,
                    purpose="online_search",
                ),
            )
        raise ValueError(f"Unknown school data source: {source}")
