from collections.abc import Callable
from pathlib import Path

from eduescale.application.ports import (
    OfflineDatabaseRepository,
    SearchProgress,
    SearchSchoolBatch,
)
from eduescale.domain.offline_search import LocalSearchFilter


class SearchOffline:
    def __init__(self, repository: OfflineDatabaseRepository):
        self._repository = repository

    def execute(
        self,
        source_path: Path,
        output_path: Path,
        filters: list[LocalSearchFilter],
        cancelled: Callable[[], bool],
        progress: SearchProgress,
        school_batch: SearchSchoolBatch | None = None,
    ) -> tuple[int, int]:
        return self._repository.filter(
            source_path, output_path, filters, cancelled, progress, school_batch
        )

    def stream_schools(
        self,
        database_path: Path,
        cancelled: Callable[[], bool],
        school_batch: SearchSchoolBatch,
    ) -> None:
        self._repository.stream_schools(database_path, cancelled, school_batch)
