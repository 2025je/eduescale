from collections.abc import Callable
from pathlib import Path

from eduescale.application.models import OfflineDatabaseLocationSummary
from eduescale.application.offline.inspect_database import InspectDatabase
from eduescale.application.offline.search_offline import SearchOffline
from eduescale.application.offline.update_database import UpdateDatabase
from eduescale.application.ports import (
    OfflineDatabaseRepository,
    SearchProgress,
    SearchSchoolBatch,
)
from eduescale.domain.offline_search import LocalSearchFilter


class OfflineDatabaseUseCases:
    def __init__(
        self,
        repository: OfflineDatabaseRepository,
        *,
        inspect: InspectDatabase | None = None,
        search: SearchOffline | None = None,
        update: UpdateDatabase | None = None,
    ):
        self._inspect = inspect if inspect is not None else InspectDatabase(repository)
        self._search = search if search is not None else SearchOffline(repository)
        self._update = update if update is not None else UpdateDatabase(repository)

    def validate(self, database_path: Path) -> None:
        self._inspect.validate(database_path)

    def stream_schools(
        self,
        database_path: Path,
        cancelled: Callable[[], bool],
        school_batch: SearchSchoolBatch,
    ) -> None:
        self._search.stream_schools(database_path, cancelled, school_batch)

    def read_metadata(self, database_path: Path) -> dict[str, str]:
        return self._inspect.read_metadata(database_path)

    def inspect(
        self,
        database_path: Path,
    ) -> tuple[dict[str, str], OfflineDatabaseLocationSummary]:
        return self._inspect.execute(database_path)

    def publish_download(
        self,
        staged_path: Path,
        target_path: Path,
        *,
        total_records: int,
        unique_records: int,
        pages: int,
        updated_at: str | None = None,
    ) -> dict[str, str]:
        return self._update.execute(
            staged_path,
            target_path,
            total_records=total_records,
            unique_records=unique_records,
            pages=pages,
            updated_at=updated_at,
        )

    def search(
        self,
        source_path: Path,
        output_path: Path,
        filters: list[LocalSearchFilter],
        cancelled: Callable[[], bool],
        progress: SearchProgress,
        school_batch: SearchSchoolBatch | None = None,
    ) -> tuple[int, int]:
        return self._search.execute(
            source_path,
            output_path,
            filters,
            cancelled,
            progress,
            school_batch,
        )
