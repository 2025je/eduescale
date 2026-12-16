import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from eduescale_contracts.schools import SchoolFilters
from PySide6.QtCore import QObject, QUrl, Signal

from eduescale.gui.application import create_view_model
from eduescale.gui.services.progress import ProgressMetrics
from eduescale.gui.viewmodels.offline_map import OfflineMapViewModel


def test_offline_map_viewmodel_coordinates_refresh_details_and_errors(tmp_path, qtbot):
    class Runner(QObject):
        viewportReceived = Signal(list, bool)
        failed = Signal(str)
        finished = Signal()

        def __init__(self):
            super().__init__()
            self.starts = []
            self.cancellations = 0

        def start(self, path):
            self.starts.append(path)

        def cancel(self):
            self.cancellations += 1

        def set_viewport(self, bounds):
            pass

        def shutdown(self):
            pass

    runner = Runner()
    model = OfflineMapViewModel(runner)
    resets = []
    changes = []
    errors = []
    model.locationsCleared.connect(lambda: resets.append(True))
    model.detailsChanged.connect(changes.append)
    model.errorRaised.connect(lambda title, details: errors.append((title, details)))
    path = tmp_path / "schools.sqlite3"
    path.touch()

    with qtbot.waitSignal(model.locationsCleared, timeout=5000):
        model.set_visible(True, "offline", path)
    with qtbot.assertNotEmitted(model.locationsCleared):
        model.set_visible(True, "offline", path)
    assert runner.starts == [path]
    assert runner.cancellations == 1
    with qtbot.waitSignal(model.detailsChanged, timeout=5000) as signal:
        runner.viewportReceived.emit(
            [
                {
                    "schoolId": "1",
                    "nombre": "Colegio",
                    "longitud": -77,
                    "latitud": -12,
                    "gestionTipo": "publica",
                    "nivelGlifos": "P",
                }
            ],
            False,
        )
    assert changes == [["1"]]
    assert signal.args == [["1"]]
    details = model.details("1")
    details["nombre"] = "Modificado"
    assert model.details("1")["nombre"] == "Colegio"

    with qtbot.waitSignals(
        [model.locationsCleared, model.errorRaised], timeout=5000, order="strict"
    ):
        runner.failed.emit("fallo")
    assert len(resets) == 2
    assert model.details("1") == {}
    assert errors == [("No se pudieron mostrar colegios de la base offline", "fallo")]


def test_default_offline_database_uses_application_data_directory(
    mocker,
    tmp_path,
    fake_location_service,
    fake_download_runner,
    fake_export_runner,
    fake_local_database_search_runner,
):
    app_data_directory = tmp_path / "AppData" / "Local"
    mocker.patch.dict(os.environ, {"LOCALAPPDATA": str(app_data_directory)})
    view_model = create_view_model(
        fake_location_service,
        fake_download_runner,
        fake_export_runner,
        fake_local_database_search_runner,
    )

    try:
        default_path = Path(QUrl(view_model.defaultOfflineDatabaseUrl).toLocalFile())

        assert default_path == app_data_directory / "EduEscale" / "escale.sqlite3"
    finally:
        view_model.shutdown()


def test_offline_source_filters_the_selected_local_database(
    view_model_components,
    tmp_path,
):
    view_model, download_runner, _errors = view_model_components
    local_runner = view_model._school_search_workflow._local_database_search_runner
    database_path = tmp_path / "offline.sqlite3"
    with closing(sqlite3.connect(database_path)) as database:
        database.execute(
            """
            CREATE TABLE records (
                region TEXT NOT NULL,
                province TEXT NOT NULL,
                district TEXT NOT NULL,
                payload TEXT NOT NULL
            )
            """
        )
        database.executemany(
            "INSERT INTO records VALUES (?, ?, ?, ?)",
            [
                ("Loreto", "Maynas", "Iquitos", "{}"),
                ("Loreto", "Maynas", "Iquitos", "{}"),
                ("Lima", "Lima", "Miraflores", "{}"),
            ],
        )
        database.commit()

    assert view_model.selectOfflineDatabase(
        QUrl.fromLocalFile(str(database_path)).toString()
    )
    view_model.startSearch(
        QUrl.fromLocalFile(str(tmp_path / "schools.xlsx")).toString(),
        [
            {
                "region_code": "15",
                "management": "publica",
                "level": "primaria",
            }
        ],
    )

    assert view_model.dataSource == "offline"
    assert view_model._preferences.offline_database_path() == database_path
    summary = view_model.offlineDatabaseLocationSummary
    assert summary["total_schools"] == 3
    assert summary["department_count"] == 2
    assert summary["district_count"] == 2
    assert download_runner.started_requests == []
    assert local_runner.started_requests[0][0] == database_path
    offline_filter = local_runner.started_requests[0][1][0]
    assert offline_filter.region == view_model.mapDepartmentMetadata["15"]["name"]
    assert offline_filter.management == ("publica",)
    assert offline_filter.level == ("primaria",)
    local_runner.progressChanged.emit(
        ProgressMetrics(received=2, total=5, unique=1, pages=0)
    )
    assert view_model.progressMessage == "Base offline · 2 de 5 registros · 1 coinciden"
    school = {"nombre": "Colegio", "codigo_local": "123", "nivel": "primaria"}
    local_runner.schoolsReceived.emit([school, school])
    local_runner.completed.emit(str(tmp_path / "results.sqlite3"), 2, 2, 0)
    assert "1 colegio sin coordenadas válidas" in view_model.schoolDataQualitySummary
    assert "1 registro idéntico repetido" in view_model.schoolDataQualitySummary
    assert "fecha de actualización de la base local desconocida" in (
        view_model.schoolDataQualitySummary
    )
    view_model._initial_database_metadata_pending = True
    view_model._initial_database_metadata_loaded(
        database_path, {"updated_at": "2000-01-01T00:00:00Z"}
    )
    assert "base local sin actualizar durante 7 días o más" in (
        view_model.schoolDataQualitySummary
    )


def test_offline_map_reloads_after_database_update(
    view_model_components, tmp_path, qtbot
):
    view_model, download_runner, errors = view_model_components
    database_path = tmp_path / "offline.sqlite3"
    staged_path = tmp_path / "staged.sqlite3"

    def create_database(path, latitude):
        with closing(sqlite3.connect(path)) as database:
            database.execute(
                "CREATE TABLE records (region TEXT, province TEXT, district TEXT, payload TEXT)"
            )
            database.execute(
                "INSERT INTO records VALUES (?, ?, ?, ?)",
                (
                    "Lima",
                    "Lima",
                    "Lima",
                    json.dumps(
                        {
                            "nombre": "Colegio",
                            "codigo_local": "123",
                            "latitud": latitude,
                            "longitud": -77.2,
                        }
                    ),
                ),
            )
            database.commit()

    create_database(database_path, -12.1)
    points = []
    resets = []
    view_model.offlineMapLocationsReceived.connect(points.extend)
    view_model.offlineMapLocationsCleared.connect(lambda: resets.append(True))
    view_model.setOfflineMapViewport(-180, -90, 180, 90)
    view_model.setOfflineMapVisible(True)
    with qtbot.waitSignal(view_model.offlineMapLocationsReceived, timeout=5000):
        assert view_model.selectOfflineDatabase(
            QUrl.fromLocalFile(str(database_path)).toString()
        )
    assert len(points) == 1
    assert points[0]["latitud"] == -12.1
    school_id = points[0]["schoolId"]
    assert view_model.offlineSchoolDetails(school_id)["latitud"] == -12.1

    create_database(staged_path, -3.7)
    assert view_model.updateOfflineDatabase(
        QUrl.fromLocalFile(str(database_path)).toString()
    )
    with qtbot.waitSignal(view_model.offlineMapLocationsReceived, timeout=5000):
        download_runner.completed.emit(str(staged_path), 1, 1, 1)
    assert len(points) == 2
    assert points[1]["latitud"] == -3.7
    assert view_model.offlineSchoolDetails(school_id)["latitud"] == -3.7
    assert len(resets) >= 3
    assert not errors

    with qtbot.waitSignal(view_model.offlineMapLocationsCleared, timeout=5000):
        view_model.setDataSource("online")
    assert len(resets) >= 4
    assert view_model.offlineSchoolDetails(school_id) == {}


def test_updates_offline_database_and_records_download_statistics(
    view_model_components,
    tmp_path,
    qtbot,
):
    view_model, download_runner, _errors = view_model_components
    database_path = tmp_path / "offline.sqlite3"
    staged_path = tmp_path / "staged.sqlite3"

    assert view_model.updateOfflineDatabase(
        QUrl.fromLocalFile(str(database_path)).toString()
    )
    assert download_runner.started_requests == [
        (database_path, [SchoolFilters()], "database_update")
    ]

    with closing(sqlite3.connect(staged_path)) as database:
        database.execute(
            """
            CREATE TABLE records (
                region TEXT NOT NULL,
                province TEXT NOT NULL,
                district TEXT NOT NULL,
                payload TEXT NOT NULL
            )
            """
        )
        database.execute(
            "INSERT INTO records VALUES (?, ?, ?, ?)",
            ("Loreto", "Maynas", "Iquitos", '{"nombre":"Ejemplo"}'),
        )
        database.commit()

    with qtbot.waitSignal(view_model.stateChanged, timeout=5000):
        download_runner.completed.emit(str(staged_path), 2, 1, 1)

    assert database_path.is_file()
    assert not staged_path.exists()
    assert "1 colegio único" in view_model.statusText
    assert "1 página" in view_model.statusText
    assert "1 colegio" in view_model.offlineDatabaseStats
    assert "2 resultados" in view_model.offlineDatabaseStats
    original_stats = view_model.offlineDatabaseStats
    view_model.setDataSource("online")
    view_model.setDataSource("offline")
    assert view_model.offlineDatabaseStats == original_stats


def test_switching_to_offline_reports_metadata_errors_and_missing_files(
    view_model_components, tmp_path, mocker
):
    view_model, _, errors = view_model_components
    path = tmp_path / "offline.sqlite3"
    path.touch()
    view_model._offline_database_path = path
    mocker.patch.object(
        view_model._offline_database_use_cases,
        "read_metadata",
        side_effect=ValueError("Base dañada"),
    )
    view_model.setDataSource("offline")
    assert errors[-1] == ("No se pudieron leer las estadísticas", "Base dañada")
    assert "No se pudieron leer" in view_model.offlineDatabaseStats

    view_model.setDataSource("online")
    path.unlink()
    view_model.setDataSource("offline")
    assert view_model.offlineDatabaseStats == "Sin base local disponible."


def test_cancelled_offline_database_update_preserves_existing_file(
    view_model_components,
    tmp_path,
    qtbot,
):
    view_model, download_runner, _errors = view_model_components
    database_path = tmp_path / "offline.sqlite3"
    database_path.write_bytes(b"existing database")

    assert view_model.updateOfflineDatabase(
        QUrl.fromLocalFile(str(database_path)).toString()
    )
    with qtbot.waitSignal(view_model.stateChanged, timeout=5000):
        download_runner.cancelled.emit()

    assert database_path.read_bytes() == b"existing database"
    assert view_model._operations._database_update_target is None
    assert "base anterior se conservó" in view_model.statusText


def test_invalid_offline_update_does_not_replace_existing_database(
    view_model_components,
    mocker,
    tmp_path,
    qtbot,
):
    view_model, download_runner, _errors = view_model_components
    database_path = tmp_path / "offline.sqlite3"
    database_path.write_bytes(b"existing database")

    def reject_metadata(*_args, **_kwargs):
        raise TypeError("metadata inválida")

    mocker.patch.object(
        view_model._offline_database_use_cases,
        "publish_download",
        reject_metadata,
    )
    assert view_model.updateOfflineDatabase(
        QUrl.fromLocalFile(str(database_path)).toString()
    )
    with qtbot.waitSignal(view_model.errorRaised, timeout=5000) as error:
        download_runner.completed.emit(str(tmp_path / "staged.sqlite3"), 2, 1, 1)

    assert error.args == ["No se pudo actualizar la base offline", "metadata inválida"]
    assert database_path.read_bytes() == b"existing database"
    assert not view_model.operationRunning
    assert view_model._operations._database_update_target is None
    assert "No se pudo actualizar la base offline" in view_model.statusText


def test_database_update_blocks_overlapping_operations_and_reports_failure(
    view_model_components, tmp_path, qtbot
):
    view_model, download_runner, errors = view_model_components
    database_url = QUrl.fromLocalFile(str(tmp_path / "offline.sqlite3")).toString()
    assert view_model.updateOfflineDatabase(database_url)
    assert view_model.operationRunning
    assert not view_model.updateOfflineDatabase(database_url)
    assert errors[-1][0] == "Operación en curso"

    with qtbot.waitSignal(view_model.errorRaised, timeout=5000) as error:
        download_runner.failed.emit("Error de descarga", "Sin conexión")

    assert error.args == ["Error de descarga", "Sin conexión"]
    assert not view_model.operationRunning
    assert not view_model.progressVisible
    assert "base anterior se conservó" in view_model.statusText
    assert errors[-1] == ("Error de descarga", "Sin conexión")


def test_offline_search_keeps_database_update_statistics(
    view_model_components, tmp_path
):
    view_model, _download_runner, _errors = view_model_components
    view_model._offline_database_stats = (
        "1 colegio único de 2 resultados · 1 página verificada · actualizada ayer"
    )

    view_model._operations._search_completed(
        str(tmp_path / "filtered.sqlite3"), 2, 1, 0, True
    )

    assert "1 de 2 registros coinciden" in view_model.statusText
    assert view_model.offlineDatabaseStats == (
        "1 colegio único de 2 resultados · 1 página verificada · actualizada ayer"
    )
