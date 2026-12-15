import logging

import pytest
from PySide6.QtCore import QUrl

from eduescale.gui.services.progress import ProgressMetrics


@pytest.mark.parametrize(
    ("result", "outcome"),
    [("success", "Completada"), ("failure", "Fallida"), ("cancel", "Cancelada")],
)
def test_search_records_final_outcome(
    view_model_components, tmp_path, caplog, result, outcome
):
    view_model, runner, _ = view_model_components
    with caplog.at_level(logging.INFO, logger="eduescale.task_timings"):
        view_model.startSearch(
            QUrl.fromLocalFile(str(tmp_path / "request.xlsx")).toString(),
            [{"management": "publica", "level": "primaria"}],
        )
        if result == "success":
            runner.completed.emit(str(tmp_path / "schools.sqlite3"), 1, 1, 1)
        elif result == "failure":
            runner.failed.emit("Error", "Sin conexión")
        else:
            view_model.cancelOperation()
            runner.cancelled.emit()
    records = [r for r in caplog.records if r.name == "eduescale.task_timings"]
    assert len(records) == 1
    assert records[0].task_name == "Búsqueda en ESCALE"
    assert records[0].task_outcome == outcome


def test_management_selection_is_required(view_model_components):
    view_model, download_runner, errors = view_model_components
    view_model.startSearch(
        "file:///tmp/schools.xlsx",
        [{"management": "", "level": "primaria"}],
    )

    assert len(errors) == 1
    assert "Gestión" in errors[0][1]
    assert download_runner.started_requests == []


def test_education_level_selection_is_required(view_model_components):
    view_model, download_runner, errors = view_model_components
    view_model.startSearch(
        "file:///tmp/schools.xlsx",
        [{"management": "publica", "level": ""}],
    )

    assert len(errors) == 1
    assert "Nivel educativo" in errors[0][1]
    assert download_runner.started_requests == []


def test_rejects_non_local_output_urls(view_model_components):
    view_model, download_runner, errors = view_model_components
    view_model.startSearch(
        "https://example.invalid/schools.xlsx",
        [{"management": "publica", "level": "primaria"}],
    )

    assert errors == [
        ("Ruta no válida", "Selecciona un archivo local para guardar el Excel.")
    ]
    assert download_runner.started_requests == []


def test_starts_download_with_multiple_filter_sets(view_model_components, caplog):
    view_model, download_runner, _errors = view_model_components
    with caplog.at_level(logging.INFO, logger="eduescale"):
        view_model.startSearch(
            "file:///tmp/schools.xlsx",
            [
                {
                    "region_code": "01",
                    "management": "publica",
                    "level": "primaria",
                },
                {
                    "region_code": "02",
                    "management": "privada",
                    "level": "primaria,secundaria",
                },
            ],
        )

    start_record = next(
        record
        for record in caplog.records
        if record.message == "Starting school search."
    )
    assert start_record.data_source == "online"
    assert start_record.filter_count == 2
    assert len(download_runner.started_requests) == 1
    filters = download_runner.started_requests[0][1]
    assert len(filters) == 2
    assert filters[0].region_code == "01"
    assert filters[1].region_code == "02"
    assert filters[1].level == ("primaria", "secundaria")
    download_runner.progressChanged.emit(
        ProgressMetrics(
            received=50,
            total=100,
            unique=48,
            pages=1,
            failed=1,
        )
    )
    assert view_model.progressMessage == (
        "50 de 100 resultados · 48 colegios únicos · 1 página · 1 página fallida"
    )


def test_cancel_download_updates_status_after_runner_confirms(
    view_model_components, qtbot
):
    view_model, download_runner, _errors = view_model_components
    view_model.startSearch(
        "file:///tmp/schools.xlsx",
        [{"management": "publica", "level": "primaria"}],
    )

    view_model.cancelOperation()
    assert download_runner.cancel_requests == 1
    assert view_model.operationRunning

    with qtbot.waitSignal(view_model.schoolSearchStopped, timeout=5000) as stopped:
        download_runner.cancelled.emit()

    assert stopped.args == ["cancelled"]
    assert not view_model.operationRunning
    assert "cancelada" in view_model.statusText


def test_school_batches_add_one_point_and_update_aggregated_details(
    view_model_components, qtbot
):
    view_model, download_runner, _errors = view_model_components
    first_record = {
        "nombre": "Colegio Ejemplo",
        "direccion": "Av. Principal",
        "localidad": "Localidad",
        "cp": "Centro poblado",
        "turno": "Mañana",
        "alumnos": 10,
        "secciones": 2,
        "longitud": -77.2,
        "latitud": -12.1,
        "distrito": "Distrito",
        "provincia": "Provincia",
        "region": "Departamento",
        "gestion": "publica",
        "nivel": "primaria",
        "codigo_local": "000123",
    }
    second_record = {
        **first_record,
        "turno": "Tarde",
        "alumnos": 20,
        "secciones": 3,
        "nivel": "secundaria",
    }

    with qtbot.waitSignal(view_model.schoolLocationsReceived, timeout=5000) as signal:
        download_runner.schoolsReceived.emit([first_record])
    locations = signal.args[0]
    assert len(locations) == 1
    school_id = locations[0]["schoolId"]
    with qtbot.assertNotEmitted(view_model.schoolLocationsReceived):
        download_runner.schoolsReceived.emit([second_record])

    details = view_model.schoolDetails(school_id)
    assert details["niveles"] == ["primaria", "secundaria"]
    assert details["alumnos"] == 30
    assert details["secciones"] == 5


def test_download_completed_makes_results_available_without_exporting_files(
    view_model_components,
    tmp_path,
    qtbot,
):
    view_model, download_runner, _errors = view_model_components
    database_path = tmp_path / "schools.sqlite3"

    view_model.startSearch(
        QUrl.fromLocalFile(str(tmp_path / "request.xlsx")).toString(),
        [{"management": "publica", "level": "primaria"}],
    )
    with qtbot.waitSignal(view_model.schoolSearchCompleted, timeout=5000):
        download_runner.completed.emit(str(database_path), 2, 2, 1)

    assert "2 colegios" in view_model.statusText
    assert not (tmp_path / "schools.xlsx").exists()
    assert not (tmp_path / "schools.eduescale").exists()
    assert not (tmp_path / "schools.pdf").exists()
    assert view_model._exports.dataset_path == database_path
    assert view_model.exportsAvailable


def test_online_quality_summary_tracks_unlocated_and_deduplicated_records(
    view_model_components, tmp_path
):
    view_model, runner, _ = view_model_components
    view_model.startSearch(
        QUrl.fromLocalFile(str(tmp_path / "request.xlsx")).toString(),
        [{"management": "publica", "level": "primaria"}],
    )
    runner.schoolsReceived.emit(
        [{"nombre": "Colegio", "codigo_local": "123", "nivel": "primaria"}]
    )
    runner.progressChanged.emit(
        ProgressMetrics(received=3, total=3, accepted=3, unique=1, pages=1)
    )
    runner.completed.emit(str(tmp_path / "schools.sqlite3"), 3, 1, 1)

    assert "1 colegio sin coordenadas válidas" in view_model.schoolDataQualitySummary
    assert "2 registros idénticos descartados" in view_model.schoolDataQualitySummary
    assert "fecha de actualización de cada colegio desconocida" in (
        view_model.schoolDataQualitySummary
    )

    view_model.startSearch(
        QUrl.fromLocalFile(str(tmp_path / "another.xlsx")).toString(),
        [{"management": "publica", "level": "primaria"}],
    )
    assert "0 colegios sin coordenadas válidas" in view_model.schoolDataQualitySummary
    assert "información no disponible" in view_model.schoolDataQualitySummary


def test_search_lifecycle_signals_and_failure_are_forwarded(
    view_model_components, qtbot
):
    view_model, download_runner, errors = view_model_components
    view_model.startSearch(
        "file:///tmp/schools.xlsx",
        [{"management": "publica", "level": "primaria"}],
    )
    with qtbot.waitSignal(view_model.schoolSearchStarted, timeout=5000):
        download_runner.started.emit()
    assert view_model.operationRunning

    with qtbot.waitSignal(view_model.schoolSearchStopped, timeout=5000) as stopped:
        download_runner.failed.emit("Error de búsqueda", "Sin conexión")

    assert stopped.args == ["failed"]
    assert not view_model.operationRunning
    assert not view_model.exportsAvailable
    assert not view_model.progressVisible
    assert view_model.statusText == "Error de búsqueda"
    assert errors[-1] == ("Error de búsqueda", "Sin conexión")
