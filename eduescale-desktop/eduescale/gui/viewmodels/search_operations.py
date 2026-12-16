import logging
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal, Slot

from eduescale.application.errors import DataAccessError
from eduescale.application.schools.data_quality import SchoolDataQuality
from eduescale.application.schools.get_school_details import GetSchoolDetails
from eduescale.application.schools.school_map import SchoolMapState
from eduescale.gui.contracts.ports import DataSource, OfflineMapRunnerPort
from eduescale.gui.models.school_table import SchoolTableModel
from eduescale.gui.services.database_reminder import database_freshness
from eduescale.gui.services.offline_database_update import (
    OfflineDatabaseUpdateServicePort,
)
from eduescale.gui.services.school_search_service import (
    SchoolSearchRequestError,
    SchoolSearchRequestServicePort,
)
from eduescale.gui.services.school_search_workflow import (
    SchoolSearchWorkflowPort,
    SearchProgress,
)
from eduescale.gui.services.task_timings import TaskOutcome, TaskTimer
from eduescale.gui.viewmodels.exports import ExportViewModel

LOGGER = logging.getLogger(__name__)


class SearchOperationsViewModel(QObject):
    stateChanged = Signal()
    errorRaised = Signal(str, str)
    schoolLocationsReceived = Signal(list)
    schoolSearchStarted = Signal()
    schoolSearchCompleted = Signal()
    schoolSearchStopped = Signal(str)
    databasePublished = Signal(object, object)
    databasePublishFailed = Signal()

    def __init__(
        self,
        workflow: SchoolSearchWorkflowPort,
        request_service: SchoolSearchRequestServicePort,
        update_service: OfflineDatabaseUpdateServicePort,
        offline_map_runner: OfflineMapRunnerPort,
        exports: ExportViewModel,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._workflow = workflow
        self._request_service = request_service
        self._update_service = update_service
        self._offline_map_runner = offline_map_runner
        self._exports = exports
        self.status_text = "Límites distritales cargados."
        self.progress_visible = False
        self.progress_value = 0
        self.progress_maximum = 0
        self.progress_message = ""
        self.progress_indeterminate = True
        self.running = False
        self.cancel_requested = False
        self._school_search_active = False
        self._school_map = SchoolMapState()
        self._quality = SchoolDataQuality(check_duplicates=False)
        self._quality_source: DataSource = "online"
        self._quality_freshness = "unknown"
        self._quality_offline_path: Path | None = None
        self._online_duplicates: int | None = None
        self._get_school_details = GetSchoolDetails(self._school_map)
        self.school_table = SchoolTableModel(self)
        self._database_update_target: Path | None = None
        self._task_timer: TaskTimer | None = None
        workflow.started.connect(self._started)
        workflow.progressChanged.connect(self._progress)
        workflow.schoolsReceived.connect(self._receive_school_batch)
        workflow.searchCompleted.connect(self._search_completed)
        workflow.databaseUpdateCompleted.connect(self._database_update_completed)
        workflow.cancelled.connect(self._cancelled)
        workflow.failed.connect(self._failed)
        workflow.warning.connect(self._warning)

    def school_details(self, school_id: str) -> dict[str, object]:
        details = self._get_school_details.execute(school_id) if school_id else None
        if details is None or details["longitud"] is None or details["latitud"] is None:
            LOGGER.warning("Requested details for unknown school %s.", school_id)
            return {}
        return details

    def start_search(
        self,
        output_url: str,
        filter_sets: list[dict[str, object]],
        data_source: DataSource,
        offline_database_path: Path | None,
        offline_updated_at: str | None,
    ) -> None:
        if self.running or self._exports.running:
            self.errorRaised.emit(
                "Operación en curso",
                "Espera a que termine la operación actual antes de buscar.",
            )
            return
        try:
            request = self._request_service.prepare(
                output_url, filter_sets, data_source, offline_database_path
            )
        except SchoolSearchRequestError as error:
            LOGGER.warning("Search request rejected: %s", error.title)
            self.errorRaised.emit(error.title, error.details)
            return

        self._exports.begin_search(request.output_path, request.summary)
        self.cancel_requested = False
        self._school_search_active = True
        self._school_map.clear()
        self._quality = SchoolDataQuality(check_duplicates=data_source == "offline")
        self._quality_source = data_source
        self._quality_offline_path = (
            offline_database_path if data_source == "offline" else None
        )
        self._quality_freshness = (
            database_freshness(offline_updated_at, datetime.now(timezone.utc))
            if data_source == "offline"
            else "unknown"
        )
        self._online_duplicates = None
        self.school_table.clear()
        self._database_update_target = None
        self.running = True
        self.progress_visible = True
        self.progress_value = 0
        self.progress_maximum = 0
        self.progress_indeterminate = True
        if data_source == "offline":
            self.progress_message = "Buscando en la base offline..."
            self.status_text = "Leyendo la base local de EduEscale..."
        else:
            self.progress_message = "Conectando con ESCALE..."
            self.status_text = "Consultando el total de registros en ESCALE..."
        self.stateChanged.emit()
        LOGGER.info(
            "Starting school search.",
            extra={
                "data_source": data_source,
                "filter_count": len(request.filter_sets),
            },
        )
        self._task_timer = TaskTimer(
            "Búsqueda en base offline"
            if data_source == "offline"
            else "Búsqueda en ESCALE"
        )
        try:
            self._workflow.start_search(request, data_source)
        except Exception:
            self._finish_task("Fallida")
            raise

    def update_database(self, output_url: str) -> bool:
        if self.running or self._exports.running:
            self.errorRaised.emit(
                "Operación en curso",
                "Espera a que termine la operación actual antes de actualizar la base.",
            )
            return False
        selected_url = QUrl(output_url)
        if not selected_url.isLocalFile():
            self.errorRaised.emit(
                "Ruta no válida",
                "Selecciona dónde guardar la base SQLite descargada.",
            )
            return False
        database_path = Path(selected_url.toLocalFile())
        if database_path.suffix.lower() != ".sqlite3":
            self.errorRaised.emit(
                "Formato no válido",
                "La base offline debe usar la extensión .sqlite3.",
            )
            return False
        self._database_update_target = database_path
        self.cancel_requested = False
        self.running = True
        self.progress_visible = True
        self.progress_value = 0
        self.progress_maximum = 0
        self.progress_indeterminate = True
        self.progress_message = (
            "Descargando la base completa de ESCALE; puede tardar hasta 60 minutos..."
        )
        self.status_text = "Consultando el total de registros de ESCALE..."
        self.stateChanged.emit()
        LOGGER.info("Updating offline database at %s.", database_path)
        self._task_timer = TaskTimer("Actualizar base offline")
        try:
            self._workflow.start_database_update(database_path)
        except Exception:
            self._finish_task("Fallida")
            raise
        return True

    def _finish_task(self, outcome: TaskOutcome) -> None:
        if self._task_timer is not None:
            self._task_timer.finish(outcome)
            self._task_timer = None

    def cancel(self) -> None:
        if self.running and not self.cancel_requested:
            LOGGER.info("Cancellation requested by the user.")
            self.cancel_requested = True
            self.stateChanged.emit()
            self._workflow.cancel()

    def shutdown(self) -> None:
        self._finish_task("Cancelada")

    def export_started(self, message: str) -> None:
        self.progress_visible = True
        self.progress_indeterminate = True
        self.progress_message = message
        self.status_text = message
        self.stateChanged.emit()

    def export_finished(self, message: str) -> None:
        self.progress_visible = False
        self.progress_indeterminate = False
        self.progress_message = ""
        self.status_text = message
        self.stateChanged.emit()

    @Slot()
    def _started(self) -> None:
        self.running = True
        if self._school_search_active:
            self.schoolSearchStarted.emit()
        self.stateChanged.emit()

    @Slot(object)
    def _receive_school_batch(self, records: object) -> None:
        if not isinstance(records, list):
            LOGGER.error("Received an invalid batch of school records.")
            return
        try:
            new_points = self._school_map.add_batch(records)
            self._quality.add_records(records)
            self._quality.update_schools(self._school_map.changed_schools)
        except (TypeError, ValueError) as error:
            LOGGER.exception("Could not prepare school locations for the map.")
            self.errorRaised.emit(
                "No se pudieron mostrar colegios en el mapa", str(error)
            )
            return
        self.school_table.upsert(self._school_map.changed_schools)
        if new_points:
            self.schoolLocationsReceived.emit(new_points)

    @Slot(object)
    def _progress(self, progress: SearchProgress) -> None:
        metrics = progress.metrics
        if progress.operation == "online_search" and metrics.accepted is not None:
            if metrics.accepted < metrics.unique:
                LOGGER.error(
                    "Invalid download progress: accepted records below unique."
                )
                self._online_duplicates = None
            else:
                self._online_duplicates = metrics.accepted - metrics.unique
        LOGGER.debug(
            "Download progress: %d/%d results received across %d pages.",
            metrics.received,
            metrics.total,
            metrics.pages,
        )
        self.progress_value = metrics.received if metrics.total else 1
        self.progress_maximum = max(metrics.total, metrics.received, 1)
        self.progress_indeterminate = False
        message = self._format_progress_message(progress)
        self.progress_message = message
        self.status_text = message
        self.stateChanged.emit()

    def initial_metadata_loaded(self, path: Path, metadata: dict[str, str]) -> None:
        if path == self._quality_offline_path:
            self._quality_freshness = database_freshness(
                metadata.get("updated_at"), datetime.now(timezone.utc)
            )
            self.stateChanged.emit()

    @property
    def quality_summary(self) -> str:
        unlocated = self._quality.unlocated_schools
        school_label = "colegio" if unlocated == 1 else "colegios"
        parts = [f"{unlocated:,} {school_label} sin coordenadas válidas"]
        if self._quality_source == "offline":
            count = self._quality.duplicate_records
            parts.append(
                f"{count:,} "
                + (
                    "registro idéntico repetido"
                    if count == 1
                    else "registros idénticos repetidos"
                )
            )
            parts.append(
                {
                    "stale": "base local sin actualizar durante 7 días o más",
                    "recent": "base local actualizada hace menos de 7 días",
                    "unknown": "fecha de actualización de la base local desconocida",
                }[self._quality_freshness]
            )
        elif self._online_duplicates is None:
            parts.append("duplicados descartados: información no disponible")
        else:
            count = self._online_duplicates
            parts.append(
                f"{count:,} "
                + (
                    "registro idéntico descartado"
                    if count == 1
                    else "registros idénticos descartados"
                )
                + " "
                "(pueden provenir de filtros superpuestos)"
            )
        parts.append("fecha de actualización de cada colegio desconocida")
        return "Calidad de datos · " + " · ".join(parts) + "."

    @staticmethod
    def _format_progress_message(progress: SearchProgress) -> str:
        metrics = progress.metrics
        if progress.operation == "offline_search":
            return (
                f"Base offline · {metrics.received:,} de {metrics.total:,} registros · "
                f"{metrics.unique:,} coinciden"
            )
        if metrics.total:
            page_label = "página" if metrics.pages == 1 else "páginas"
            message = (
                f"{metrics.received:,} de {metrics.total:,} resultados · "
                f"{metrics.unique:,} colegios únicos · "
                f"{metrics.pages} {page_label}"
            )
        else:
            message = "Sin registros"
        if metrics.failed:
            failed_label = (
                "página fallida" if metrics.failed == 1 else "páginas fallidas"
            )
            message += f" · {metrics.failed} {failed_label}"
        if metrics.resumed:
            message += f" · {metrics.resumed} páginas reutilizadas"
        if metrics.retried:
            message += f" · {metrics.retried} reintentos"
        return message

    @Slot(str, int, int, int, bool)
    def _search_completed(
        self, database_path: str, total: int, records: int, pages: int, offline: bool
    ) -> None:
        self._finish_task("Completada")
        LOGGER.info(
            "%s completed: %d unique records across %d pages; data=%s",
            "Offline search" if offline else "Extraction",
            records,
            pages,
            database_path,
        )
        self.running = False
        self.cancel_requested = False
        self.progress_visible = True
        self.progress_indeterminate = False
        self.progress_maximum = max(total, records, 1)
        self.progress_value = self.progress_maximum
        self.progress_message = "Completado"
        self._exports.complete_search(Path(database_path), not offline or records > 0)
        if offline:
            self.status_text = (
                f"Búsqueda local completada · {records:,} de {total:,} "
                "registros coinciden."
            )
        else:
            self.status_text = (
                f"Datos listos para exportar · {records:,} colegios en {pages} páginas."
            )
        self.stateChanged.emit()
        if self._school_search_active:
            self._quality.finish()
            self._school_search_active = False
            self.schoolSearchCompleted.emit()

    @Slot(str)
    def _cancelled(self, operation: str) -> None:
        self._finish_task("Cancelada")
        if operation == "database_update":
            LOGGER.info("Offline database update cancelled; existing data preserved.")
            self._database_update_target = None
            self.running = False
            self.cancel_requested = False
            self.progress_visible = False
            self.progress_indeterminate = False
            self.progress_message = ""
            self.status_text = (
                "Actualización cancelada. La base anterior se conservó; "
                "la próxima actualización comenzará desde cero."
            )
            self.stateChanged.emit()
            return
        LOGGER.info("Extraction cancelled; previous output was preserved.")
        self.running = False
        self.cancel_requested = False
        self.progress_visible = False
        self.progress_indeterminate = False
        self.progress_message = ""
        self._exports.invalidate_search()
        self.status_text = (
            "Búsqueda cancelada. El mapa muestra resultados parciales; "
            "no se puede exportar una búsqueda incompleta."
        )
        self.stateChanged.emit()
        if self._school_search_active:
            self._quality.finish()
            self._school_search_active = False
            self.schoolSearchStopped.emit("cancelled")

    @Slot(str, str, str)
    def _failed(self, operation: str, title: str, details: str) -> None:
        self._finish_task("Fallida")
        LOGGER.error("%s failed (%s): %s", operation, title, details)
        if operation == "database_update":
            self._database_update_target = None
            self.running = False
            self.cancel_requested = False
            self.progress_visible = False
            self.progress_indeterminate = False
            self.progress_message = ""
            self.status_text = (
                f"No se pudo actualizar la base offline: {title}. "
                "La base anterior se conservó; al reintentar se descargará desde cero."
            )
            self.stateChanged.emit()
            self.errorRaised.emit(title, details)
            return
        self.running = False
        self._exports.invalidate_search()
        self.cancel_requested = False
        self.progress_visible = False
        self.status_text = title
        self.stateChanged.emit()
        self.errorRaised.emit(title, details)
        if self._school_search_active:
            self._quality.finish()
            self._school_search_active = False
            self.schoolSearchStopped.emit("failed")

    @Slot(str, int, int, int)
    def _database_update_completed(
        self, database_path: str, total: int, records: int, pages: int
    ) -> None:
        target_path = self._database_update_target
        if target_path is None:
            raise RuntimeError("No hay una actualización de base offline activa.")
        self._offline_map_runner.shutdown()
        try:
            result = self._update_service.publish(
                Path(database_path),
                target_path,
                total_records=total,
                unique_records=records,
                pages=pages,
            )
        except (DataAccessError, OSError, TypeError, ValueError) as error:
            self._finish_task("Fallida")
            LOGGER.exception("Could not publish offline database %s.", target_path)
            self._database_update_target = None
            self.running = False
            self.cancel_requested = False
            self.progress_visible = False
            self.progress_indeterminate = False
            self.progress_message = ""
            self.status_text = "No se pudo actualizar la base offline."
            self.stateChanged.emit()
            self.errorRaised.emit("No se pudo actualizar la base offline", str(error))
            self.databasePublishFailed.emit()
            return

        self._finish_task("Completada")
        LOGGER.info(
            "Offline database update completed: %d unique records across %d pages.",
            records,
            pages,
        )
        if result.checkpoint_cleanup_error:
            LOGGER.warning(
                "Could not clean completed offline download checkpoint: %s",
                result.checkpoint_cleanup_error,
            )
        self._database_update_target = None
        self.databasePublished.emit(target_path, result.metadata)
        self.running = False
        self.cancel_requested = False
        self.progress_visible = True
        self.progress_indeterminate = False
        self.progress_maximum = max(total, records, 1)
        self.progress_value = self.progress_maximum
        self.progress_message = "Actualización completada"
        unique_label = "colegio único" if records == 1 else "colegios únicos"
        self.status_text = (
            f"Base offline actualizada · {records:,} {unique_label} "
            f"de {total:,} · {pages:,} "
            f"página{'s' if pages != 1 else ''}."
        )
        if result.checkpoint_cleanup_error:
            self.status_text += " No se pudo limpiar el progreso temporal."
        self.stateChanged.emit()

    @Slot(str, str)
    def _warning(self, title: str, details: str) -> None:
        LOGGER.warning("%s: %s", title, details)
        self.errorRaised.emit(title, details)
