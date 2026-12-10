from collections.abc import Callable
from functools import cached_property
from pathlib import Path

from eduescale.application.ports import (
    OfflineDatabaseRepository,
    SearchProgress,
    SearchSchoolBatch,
)
from eduescale.domain.offline_search import LocalSearchFilter


class DeferredOfflineDatabaseRepository:
    @cached_property
    def _repository(self) -> OfflineDatabaseRepository:
        from eduescale.infrastructure.persistence.local_database import (
            SqliteOfflineDatabaseRepository,
        )

        return SqliteOfflineDatabaseRepository()

    def stream_schools(
        self,
        database_path: Path,
        cancelled: Callable[[], bool],
        school_batch: SearchSchoolBatch,
    ) -> None:
        self._repository.stream_schools(database_path, cancelled, school_batch)

    def inspect(
        self, database_path: Path
    ) -> tuple[dict[str, str], list[tuple[str, str, str, int]]]:
        return self._repository.inspect(database_path)

    def validate(self, database_path: Path) -> None:
        self._repository.validate(database_path)

    def read_metadata(self, database_path: Path) -> dict[str, str]:
        return self._repository.read_metadata(database_path)

    def write_metadata(
        self,
        database_path: Path,
        *,
        updated_at: str,
        total_records: int,
        unique_records: int,
        pages: int,
    ) -> None:
        self._repository.write_metadata(
            database_path,
            updated_at=updated_at,
            total_records=total_records,
            unique_records=unique_records,
            pages=pages,
        )

    def filter(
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

    def publish(self, staged_path: Path, target_path: Path) -> None:
        self._repository.publish(staged_path, target_path)
