from pathlib import Path

import pytest

from eduescale.application.exports.export_eduescale import ExportEduEscale
from eduescale.application.exports.export_excel import ExportExcel
from eduescale.application.exports.export_pdf import ExportPdf
from eduescale.application.offline.inspect_database import InspectDatabase
from eduescale.application.offline.search_offline import SearchOffline
from eduescale.application.offline.update_database import UpdateDatabase
from eduescale.application.use_cases.export_data import ExportData
from eduescale.application.use_cases.offline_database import (
    OfflineDatabaseUseCases,
)


class _RecordingOfflineDatabaseRepository:
    def __init__(self):
        self.calls = []

    def inspect(self, database_path: Path):
        self.calls.append(("inspect", database_path))
        return {"source": "ESCALE"}, [
            ("Loreto", "Maynas", "Iquitos", 2),
            ("Lima", "Lima", "Miraflores", 1),
        ]

    def validate(self, database_path: Path):
        self.calls.append(("validate", database_path))

    def read_metadata(self, database_path: Path):
        self.calls.append(("read_metadata", database_path))
        return {"source": "ESCALE"}

    def write_metadata(
        self,
        database_path: Path,
        *,
        updated_at: str,
        total_records: int,
        unique_records: int,
        pages: int,
    ):
        self.calls.append(
            (
                "write_metadata",
                database_path,
                updated_at,
                total_records,
                unique_records,
                pages,
            )
        )

    def filter(
        self,
        source_path,
        output_path,
        filters,
        cancelled,
        progress,
        school_batch=None,
    ):
        self.calls.append(("filter", source_path, output_path))
        return 2, 1

    def publish(self, staged_path: Path, target_path: Path):
        self.calls.append(("publish", staged_path, target_path))


def test_publish_download_verifies_staged_metadata_before_replacing_target(
    tmp_path,
):
    repository = _RecordingOfflineDatabaseRepository()
    use_cases = OfflineDatabaseUseCases(repository)
    staged_path = tmp_path / "staged.sqlite3"
    target_path = tmp_path / "escale.sqlite3"

    metadata = use_cases.publish_download(
        staged_path,
        target_path,
        total_records=120,
        unique_records=100,
        pages=3,
        updated_at="2025-01-02T03:04:05+00:00",
    )

    assert metadata == {"source": "ESCALE"}
    assert repository.calls == [
        (
            "write_metadata",
            staged_path,
            "2025-01-02T03:04:05+00:00",
            120,
            100,
            3,
        ),
        ("read_metadata", staged_path),
        ("publish", staged_path, target_path),
    ]


def test_inspect_returns_validated_location_summary(tmp_path):
    repository = _RecordingOfflineDatabaseRepository()
    metadata, summary = OfflineDatabaseUseCases(repository).inspect(
        tmp_path / "schools.sqlite3"
    )

    assert metadata == {"source": "ESCALE"}
    assert summary.total_schools == 3
    assert summary.department_count == 2
    assert summary.province_count == 2
    assert summary.district_count == 2
    assert [
        (location.region, location.province, location.district, location.schools)
        for location in summary.locations
    ] == [
        ("Loreto", "Maynas", "Iquitos", 2),
        ("Lima", "Lima", "Miraflores", 1),
    ]


def test_offline_use_cases_are_independently_usable(tmp_path):
    repository = _RecordingOfflineDatabaseRepository()
    source = tmp_path / "source.sqlite3"
    output = tmp_path / "output.sqlite3"
    assert InspectDatabase(repository).execute(source)[1].total_schools == 3
    assert SearchOffline(repository).execute(
        source, output, [], lambda: False, lambda *_: None
    ) == (2, 1)
    assert UpdateDatabase(repository).execute(
        source,
        output,
        total_records=2,
        unique_records=1,
        pages=1,
        updated_at="2025-01-02T03:04:05+00:00",
    ) == {"source": "ESCALE"}
    assert repository.calls[-1] == ("publish", source, output)


def test_update_does_not_publish_when_metadata_cannot_be_read(tmp_path, mocker):
    repository = _RecordingOfflineDatabaseRepository()
    mocker.patch.object(repository, "read_metadata", side_effect=ValueError("invalid"))
    with pytest.raises(ValueError, match="invalid"):
        UpdateDatabase(repository).execute(
            tmp_path / "staged",
            tmp_path / "target",
            total_records=2,
            unique_records=1,
            pages=1,
        )
    assert not any(call[0] == "publish" for call in repository.calls)


@pytest.mark.parametrize(
    ("use_case_type", "kind"),
    [(ExportExcel, "excel"), (ExportPdf, "pdf"), (ExportEduEscale, "eduescale")],
)
def test_export_use_cases_and_generic_dispatch_preserve_options(
    tmp_path, mocker, use_case_type, kind
):
    gateway = mocker.Mock()
    source = tmp_path / "source.sqlite3"
    output = tmp_path / "output"
    if kind == "eduescale":
        use_case_type(gateway).execute(source, output, "secret", True)
        gateway.export.assert_called_once_with(
            kind, source, output, "secret", True, False
        )
    else:
        use_case_type(gateway).execute(source, output, True)
        gateway.export.assert_called_once_with(kind, source, output, None, False, True)
    gateway.reset_mock()
    ExportData(gateway).execute(kind, source, output, "secret", True, True)
    gateway.export.assert_called_once_with(kind, source, output, "secret", True, True)
