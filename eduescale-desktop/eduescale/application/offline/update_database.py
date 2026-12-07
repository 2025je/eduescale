from datetime import datetime, timezone
from pathlib import Path

from eduescale.application.ports import OfflineDatabaseRepository


class UpdateDatabase:
    def __init__(self, repository: OfflineDatabaseRepository):
        self._repository = repository

    def execute(
        self,
        staged_path: Path,
        target_path: Path,
        *,
        total_records: int,
        unique_records: int,
        pages: int,
        updated_at: str | None = None,
    ) -> dict[str, str]:
        self._repository.write_metadata(
            staged_path,
            updated_at=updated_at
            or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            total_records=total_records,
            unique_records=unique_records,
            pages=pages,
        )
        metadata = self._repository.read_metadata(staged_path)
        self._repository.publish(staged_path, target_path)
        return metadata
