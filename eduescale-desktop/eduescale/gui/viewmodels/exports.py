import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from eduescale.application.export_policy import android_data_path
from eduescale.application.exports.options import ExportOptions
from eduescale.application.ports import ExportType
from eduescale.gui.contracts.ports import ExportRunnerPort
from eduescale.gui.services.export_formats import (
    EXPORT_FORMATS,
    export_format_for_signal,
)
from eduescale.gui.services.export_history import ExportHistory, ExportHistoryStorePort
from eduescale.gui.services.export_request_service import (
    ExportRequestError,
    ExportRequestServicePort,
)
from eduescale.gui.services.preferences import DesktopPreferencesPort
from eduescale.gui.services.task_timings import TaskTimer

LOGGER = logging.getLogger(__name__)


class ExportViewModel(QObject):
    historyChanged = Signal()
    started = Signal(str)
    finished = Signal(str)
    errorRaised = Signal(str, str)

    def __init__(
        self,
        runner: ExportRunnerPort,
        request_service: ExportRequestServicePort,
        history_store: ExportHistoryStorePort,
        preferences: DesktopPreferencesPort,
        parent: QObject | None = None,
        *,
        operation_running: Callable[[], bool],
    ):
        super().__init__(parent)
        self._runner = runner
        self._request_service = request_service
        self._preferences = preferences
        self._operation_running = operation_running
        self.history = ExportHistory(history_store)
        self.running = False
        self.available = False
        self.output_path: Path | None = None
        self.dataset_path: Path | None = None
        self._search_summary = ""
        self._task_timer: TaskTimer | None = None
        runner.completed.connect(self._completed)
        runner.failed.connect(self._failed)

    def begin_search(self, output_path: Path, summary: str) -> None:
        self._search_summary = summary
        self.output_path = output_path
        if not self._preferences.save_last_export_directory(output_path.parent):
            LOGGER.error("No se pudo guardar la carpeta de exportación.")
        self.invalidate_search()

    def invalidate_search(self) -> None:
        self.dataset_path = None
        self.available = False

    def shutdown(self) -> None:
        if self._task_timer is not None:
            self._task_timer.finish("Cancelada")
            self._task_timer = None

    def complete_search(self, database_path: Path, available: bool) -> None:
        self.dataset_path = database_path
        directory = (
            self.output_path.parent
            if self.output_path is not None
            else self._next_output_path().parent
        )
        self.output_path = self._timestamped_output_path(directory)
        self.available = available

    def default_output_path(self) -> Path:
        return (
            self.output_path
            if self.available and self.output_path is not None
            else self._next_output_path()
        )

    def _next_output_path(self) -> Path:
        directory = self._preferences.last_export_directory()
        output_path = directory / "colegios_escale.xlsx"
        suffix = 1
        while self._export_path_exists(output_path):
            output_path = directory / f"colegios_escale_{suffix}.xlsx"
            suffix += 1
        return output_path

    @staticmethod
    def _export_path_exists(base_output_path: Path) -> bool:
        return (
            base_output_path.exists()
            or android_data_path(base_output_path).exists()
            or any(
                base_output_path.with_suffix(export_format.extension).exists()
                for export_format in EXPORT_FORMATS.values()
            )
        )

    @classmethod
    def _timestamped_output_path(cls, directory: Path) -> Path:
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        output_path = directory / f"colegios_escale_{timestamp}.xlsx"
        suffix = 1
        while cls._export_path_exists(output_path):
            output_path = directory / f"colegios_escale_{timestamp}_{suffix}.xlsx"
            suffix += 1
        return output_path

    def _record_history(self, export_type: str, file_name: str, status: str) -> None:
        if not self.history.record(
            export_type, file_name, status, self._search_summary
        ):
            self.errorRaised.emit(
                "No se pudo guardar el historial",
                "La exportación terminó, pero su registro no se pudo guardar.",
            )
        self.historyChanged.emit()

    def start(
        self,
        export_type: ExportType,
        output_url: str,
        password: str | None = None,
        compressed: bool = False,
        include_google_maps: bool = False,
        options: ExportOptions | None = None,
    ) -> None:
        if self.running or self._operation_running():
            self.errorRaised.emit(
                "Operación en curso",
                "Espera a que termine la operación actual antes de exportar.",
            )
            return
        if not self.available or self.dataset_path is None:
            self.errorRaised.emit(
                "Datos no disponibles",
                "Completa una descarga antes de exportar los archivos.",
            )
            return
        if self.output_path is None:
            self.errorRaised.emit(
                "Ruta no disponible",
                "No se encontró una carpeta válida para guardar la exportación.",
            )
            return

        try:
            request = self._request_service.prepare(output_url, export_type)
        except ExportRequestError as error:
            LOGGER.warning("Export request rejected: %s", error.title)
            self.errorRaised.emit(error.title, error.details)
            return
        output_path = request.output_path
        self.output_path = request.base_output_path
        if not self._preferences.save_last_export_directory(output_path.parent):
            LOGGER.error("No se pudo guardar la carpeta de exportación.")

        self.running = True
        self._task_timer = TaskTimer(f"Exportar {export_type}")
        self.started.emit(request.format.progress_message)
        LOGGER.info(
            "Starting export.",
            extra={"export_type": export_type, "compressed": compressed},
        )
        try:
            if options is not None:
                self._runner.start(
                    export_type,
                    self.dataset_path,
                    output_path,
                    password=password,
                    compressed=compressed,
                    include_google_maps=include_google_maps,
                    options=options,
                )
            elif include_google_maps:
                self._runner.start(
                    export_type,
                    self.dataset_path,
                    output_path,
                    password=password,
                    compressed=compressed,
                    include_google_maps=True,
                )
            elif password is not None or compressed:
                self._runner.start(
                    export_type,
                    self.dataset_path,
                    output_path,
                    password=password,
                    compressed=compressed,
                )
            else:
                self._runner.start(export_type, self.dataset_path, output_path)
        except Exception:
            if self._task_timer is not None:
                self._task_timer.finish("Fallida")
                self._task_timer = None
            self.running = False
            raise

    @Slot(str, str)
    def _completed(self, export_type: str, output_path: str) -> None:
        if self._task_timer is not None:
            self._task_timer.finish("Completada")
            self._task_timer = None
        self.running = False
        path = Path(output_path)
        LOGGER.info("Exported %s to %s.", export_type, path)
        self._record_history(export_type, path.name, "Completada")
        self.finished.emit(f"Archivo creado: {path.name}")
        self._open_export_file(path)

    @Slot(str, str, str)
    def _failed(self, export_type: str, details: str, file_name: str) -> None:
        if self._task_timer is not None:
            self._task_timer.finish("Fallida")
            self._task_timer = None
        self.running = False
        self._record_history(export_type, file_name, "Fallida")
        export_format = export_format_for_signal(export_type)
        export_label = export_format.label if export_format else export_type
        self.finished.emit(f"No se pudo generar {export_label}")
        error_details = details
        if file_name:
            error_details = f"{details}\nArchivo: {file_name}"
        LOGGER.error("Failed to export %s: %s", export_type, error_details)
        self.errorRaised.emit(f"No se pudo exportar {export_label}", error_details)

    def _open_export_file(self, path: Path | None) -> None:
        if path is None:
            self.errorRaised.emit(
                "Archivo no disponible",
                "Completa una descarga antes de abrir el archivo.",
            )
            return
        if not path.is_file():
            LOGGER.error("Exported file is missing: %s", path)
            self.errorRaised.emit(
                "Archivo no encontrado",
                f"No se encontró el archivo exportado:\n{path}",
            )
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            LOGGER.error("Could not open exported file: %s", path)
            self.errorRaised.emit(
                "No se pudo abrir el archivo",
                f"Windows no pudo abrir {path.name}. Comprueba que haya "
                "una aplicación asociada.",
            )
