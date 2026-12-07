import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from eduescale.application.offline.search_offline import SearchOffline
from eduescale.application.ports import OfflineDatabaseRepository
from eduescale.infrastructure.persistence.school_spatial_index import SchoolSpatialIndex


@contextmanager
def offline_school_catalog(
    database_path: Path,
    repository: OfflineDatabaseRepository,
    cancelled: Callable[[], bool],
) -> Iterator[SchoolSpatialIndex]:
    with tempfile.TemporaryDirectory(prefix="eduescale-school-catalog-") as directory:
        catalog = SchoolSpatialIndex(Path(directory) / "schools.sqlite3", create=True)
        try:
            SearchOffline(repository).stream_schools(
                database_path, cancelled, catalog.add_batch
            )
            catalog.finish()
            yield catalog
        finally:
            catalog.close()
