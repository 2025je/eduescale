import logging
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import QUrl

from eduescale.application.export_policy import android_data_path
from eduescale.gui.viewmodels import exports as view_model_module


def test_persists_only_the_latest_50_export_metadata_entries(view_model_components):
    view_model, _download_runner, _errors = view_model_components
    view_model._exports.begin_search(
        Path("schools.xlsx"), "Lima / Miraflores · primaria"
    )

    for index in range(55):
        view_model._exports._record_history(
            "excel",
            f"colegios_{index}.xlsx",
            "Completada",
        )

    assert len(view_model.exportHistory) == 50
    assert view_model.exportHistory[0]["file"] == "colegios_54.xlsx"
    assert view_model.exportHistory[-1]["file"] == "colegios_5.xlsx"
    assert view_model.exportHistory[0]["filters"] == ("Lima / Miraflores · primaria")
    assert not any("password" in key for key in view_model.exportHistory[0])


def test_default_output_url_avoids_overwriting_existing_exports(
    view_model_components,
    tmp_path,
):
    view_model, _download_runner, _errors = view_model_components
    output_path = tmp_path / "colegios_escale.xlsx"
    output_path.write_bytes(b"existing Excel")
    android_data_path(output_path).write_bytes(b"existing EduEscale")
    output_path.with_suffix(".pdf").write_bytes(b"existing PDF")
    assert view_model._preferences.save_last_export_directory(tmp_path)

    next_output = Path(QUrl(view_model.defaultOutputUrl).toLocalFile())

    assert next_output == tmp_path / "colegios_escale_1.xlsx"


def test_export_buttons_generate_and_open_the_requested_file(
    view_model_components,
    mocker,
    tmp_path,
    qtbot,
):
    view_model, _download_runner, _errors = view_model_components
    export_runner = view_model._export_runner
    output_path = tmp_path / "schools.xlsx"
    eduescale_path = android_data_path(output_path)
    pdf_path = output_path.with_suffix(".pdf")
    opened_urls = []
    mocker.patch.object(
        view_model_module,
        "QDesktopServices",
        SimpleNamespace(openUrl=lambda url: opened_urls.append(url) or True),
    )
    dataset_path = tmp_path / "schools.sqlite3"
    view_model._exports.begin_search(output_path, "")
    view_model._exports.complete_search(dataset_path, True)

    view_model.exportExcelFile(QUrl.fromLocalFile(str(output_path)).toString())
    assert export_runner.started_requests == [("excel", dataset_path, output_path)]
    output_path.write_bytes(b"Excel")
    with qtbot.waitSignal(view_model.exportHistoryChanged, timeout=5000):
        export_runner.completed.emit("excel", str(output_path))
    assert view_model.exportHistory[0]["file"] == output_path.name

    view_model.exportEduEscaleFile(QUrl.fromLocalFile(str(eduescale_path)).toString())
    assert export_runner.started_requests[-1] == (
        "eduescale",
        dataset_path,
        eduescale_path,
    )
    eduescale_path.write_text("{}", encoding="utf-8")
    with qtbot.waitSignal(view_model.exportHistoryChanged, timeout=5000):
        export_runner.completed.emit("eduescale", str(eduescale_path))
    assert view_model.exportHistory[0]["file"] == eduescale_path.name

    view_model.exportPdfFile(QUrl.fromLocalFile(str(pdf_path)).toString())
    assert export_runner.started_requests[-1] == (
        "pdf",
        dataset_path,
        pdf_path,
    )
    pdf_path.write_bytes(b"%PDF-")
    with qtbot.waitSignal(view_model.exportHistoryChanged, timeout=5000):
        export_runner.completed.emit("pdf", str(pdf_path))
    assert view_model.exportHistory[0]["file"] == pdf_path.name

    assert [Path(QUrl(url).toLocalFile()) for url in opened_urls] == [
        output_path,
        eduescale_path,
        pdf_path,
    ]


def test_starts_optional_compressed_and_protected_export(
    view_model_components, tmp_path, caplog
):
    view_model, _download_runner, _errors = view_model_components
    dataset_path = tmp_path / "schools.sqlite3"
    view_model._exports.begin_search(tmp_path / "schools.xlsx", "")
    view_model._exports.complete_search(dataset_path, True)
    output_path = tmp_path / "schools.eduescale"

    with caplog.at_level(logging.INFO, logger="eduescale"):
        view_model.exportEduEscaleFile(
            QUrl.fromLocalFile(str(output_path)).toString(),
            "contraseña segura",
            True,
        )

    start_record = next(
        record for record in caplog.records if record.message == "Starting export."
    )
    assert start_record.export_type == "eduescale"
    assert start_record.compressed is True
    assert "contraseña segura" not in repr(start_record.__dict__)
    assert view_model._export_runner.started_requests == [
        (
            "eduescale",
            dataset_path,
            output_path,
            "contraseña segura",
            True,
        )
    ]


def test_export_failure_updates_facade_progress_history_and_error(
    view_model_components, tmp_path, qtbot
):
    view_model, _, errors = view_model_components
    dataset_path = tmp_path / "schools.sqlite3"
    output_path = tmp_path / "schools.xlsx"
    view_model._exports.begin_search(output_path, "Lima")
    view_model._exports.complete_search(dataset_path, True)
    history_changes = []
    view_model.exportHistoryChanged.connect(
        lambda: history_changes.append(view_model.exportHistory[0]["status"])
    )

    view_model.exportExcelFile(QUrl.fromLocalFile(str(output_path)).toString())
    assert view_model.exportRunning
    assert view_model.progressVisible
    assert view_model.progressIndeterminate
    assert view_model.progressMessage
    with qtbot.waitSignals(
        [view_model.exportHistoryChanged, view_model.errorRaised], timeout=5000
    ):
        view_model._export_runner.failed.emit("excel", "Sin espacio", output_path.name)

    assert not view_model.exportRunning
    assert not view_model.progressVisible
    assert history_changes == ["Fallida"]
    assert view_model.exportHistory[0]["filters"] == "Lima"
    assert errors[-1] == (
        "No se pudo exportar Excel",
        "Sin espacio\nArchivo: schools.xlsx",
    )


def test_new_search_invalidates_previous_export_data(view_model_components, tmp_path):
    view_model, download_runner, errors = view_model_components
    output_url = QUrl.fromLocalFile(str(tmp_path / "schools.xlsx")).toString()
    view_model.startSearch(output_url, [{"management": "publica", "level": "primaria"}])
    download_runner.completed.emit(str(tmp_path / "schools.sqlite3"), 1, 1, 1)
    assert view_model.exportsAvailable

    view_model.startSearch(output_url, [{"management": "publica", "level": "primaria"}])
    assert not view_model.exportsAvailable
    view_model.exportExcelFile(output_url)
    assert errors[-1][0] == "Operación en curso"
    assert view_model._export_runner.started_requests == []


def test_export_and_search_reject_overlaps_and_allow_retry(
    view_model_components, tmp_path, qtbot
):
    view_model, download_runner, errors = view_model_components
    output = tmp_path / "schools.xlsx"
    url = QUrl.fromLocalFile(str(output)).toString()
    filters = [{"management": "publica", "level": "primaria"}]
    view_model._exports.begin_search(output, "")
    view_model._exports.complete_search(tmp_path / "data.sqlite3", True)

    view_model.exportExcelFile(url)
    progress = view_model.progressMessage
    with qtbot.waitSignal(view_model.errorRaised, timeout=5000) as rejected_search:
        view_model.startSearch(url, filters)
    assert rejected_search.args[0] == "Operación en curso"
    assert errors[-1][0] == "Operación en curso"
    assert not download_runner.started_requests
    assert view_model.progressMessage == progress
    assert view_model.exportsAvailable
    assert not view_model.updateOfflineDatabase(
        QUrl.fromLocalFile(str(tmp_path / "offline.sqlite3")).toString()
    )
    assert not view_model.selectOfflineDatabase(
        QUrl.fromLocalFile(str(tmp_path / "offline.sqlite3")).toString()
    )
    view_model.setDataSource("offline")
    assert view_model.dataSource == "online"
    assert errors[-1][0] == "Operación en curso"

    view_model._export_runner.failed.emit("excel", "fallo", output.name)
    view_model.startSearch(url, filters)
    assert len(download_runner.started_requests) == 1
    with qtbot.waitSignal(view_model.errorRaised, timeout=5000) as rejected_export:
        view_model.exportExcelFile(url)
    assert rejected_export.args[0] == "Operación en curso"
    assert errors[-1][0] == "Operación en curso"
    assert len(view_model._export_runner.started_requests) == 1
    download_runner.cancelled.emit()

    view_model._exports.complete_search(tmp_path / "data.sqlite3", True)
    view_model.exportExcelFile(url)
    assert len(view_model._export_runner.started_requests) == 2


def test_export_blocked_during_database_update(view_model_components, tmp_path):
    view_model, download_runner, errors = view_model_components
    output = tmp_path / "schools.xlsx"
    view_model._exports.begin_search(output, "")
    view_model._exports.complete_search(tmp_path / "data.sqlite3", True)
    assert view_model.updateOfflineDatabase(
        QUrl.fromLocalFile(str(tmp_path / "offline.sqlite3")).toString()
    )
    view_model.exportExcelFile(QUrl.fromLocalFile(str(output)).toString())
    assert errors[-1][0] == "Operación en curso"
    assert not view_model._export_runner.started_requests
    download_runner.cancelled.emit()
    view_model.exportExcelFile(QUrl.fromLocalFile(str(output)).toString())
    assert len(view_model._export_runner.started_requests) == 1


def test_export_success_reports_history_save_and_missing_file_errors(
    view_model_components, tmp_path, mocker, qtbot
):
    view_model, _, errors = view_model_components
    output_path = tmp_path / "missing.xlsx"
    view_model._exports.begin_search(output_path, "Lima")
    view_model._exports.complete_search(tmp_path / "schools.sqlite3", True)
    mocker.patch.object(view_model._exports.history._store, "save", return_value=False)
    changes = []
    view_model.exportHistoryChanged.connect(
        lambda: changes.append(view_model.exportHistory[0]["status"])
    )

    view_model.exportExcelFile(QUrl.fromLocalFile(str(output_path)).toString())
    with qtbot.waitSignal(view_model.exportHistoryChanged, timeout=5000):
        view_model._export_runner.completed.emit("excel", str(output_path))

    assert not view_model.exportRunning
    assert not view_model.progressVisible
    assert view_model.statusText == "Archivo creado: missing.xlsx"
    assert changes == ["Completada"]
    assert view_model.exportHistoryWarning == "No se pudo guardar el historial."
    assert [title for title, _ in errors] == [
        "No se pudo guardar el historial",
        "Archivo no encontrado",
    ]
