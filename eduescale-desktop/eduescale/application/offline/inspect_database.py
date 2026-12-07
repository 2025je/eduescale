from pathlib import Path

from eduescale.application.models import (
    LocationSchoolCount,
    OfflineDatabaseLocationSummary,
)
from eduescale.application.ports import OfflineDatabaseRepository


class InspectDatabase:
    def __init__(self, repository: OfflineDatabaseRepository):
        self._repository = repository

    def validate(self, database_path: Path) -> None:
        self._repository.validate(database_path)

    def read_metadata(self, database_path: Path) -> dict[str, str]:
        return self._repository.read_metadata(database_path)

    def execute(
        self, database_path: Path
    ) -> tuple[dict[str, str], OfflineDatabaseLocationSummary]:
        metadata, grouped_locations = self._repository.inspect(database_path)
        locations = tuple(
            LocationSchoolCount(
                region=region,
                province=province,
                district=district,
                schools=schools,
            )
            for region, province, district, schools in grouped_locations
        )
        return metadata, OfflineDatabaseLocationSummary(
            total_schools=sum(location.schools for location in locations),
            department_count=len({location.region for location in locations}),
            province_count=len(
                {(location.region, location.province) for location in locations}
            ),
            district_count=len(
                {
                    (location.region, location.province, location.district)
                    for location in locations
                }
            ),
            locations=locations,
        )
