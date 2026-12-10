import codecs
import json
import logging
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

from eduescale_contracts.events import EVENT_MARKER, CompletedEvent, FailedEvent
from eduescale_contracts.schools import SchoolFilters
from eduescale_contracts.snapshot import SNAPSHOT_EXTENSION
from PySide6.QtCore import (
    QByteArray,
    QObject,
    QProcess,
    QProcessEnvironment,
    QThread,
    QTimer,
    Signal,
    Slot,
)

from eduescale.application.errors import SearchCancelled
from eduescale.application.ports import CheckpointGateway
from eduescale.gui.adapters.download_output_parser import (
    DownloadOutputParseError,
    DownloadOutputParser,
    DownloadTotal,
    SchoolBatch,
)
from eduescale.gui.contracts.ports import DownloadPurpose
from eduescale.gui.services.progress import ProgressMetrics
from eduescale.infrastructure.runtime.downloader_process import downloader_command

LOGGER = logging.getLogger(__name__)

DOWNLOAD_TIMEOUT_MS = 15 * 60 * 1000
DATABASE_DOWNLOAD_TIMEOUT_MS = 60 * 60 * 1000
PROCESS_TERMINATE_GRACE_MS = 3000
CLEANUP_RETRY_DELAYS_SECONDS = (0.1, 0.25, 0.5, 1.0)
MAX_PROCESS_LOG_CHARS = 64 * 1024
MAX_PROGRESS_LINE_CHARS = 2 * 1024 * 1024


def download_process_environment() -> QProcessEnvironment:
    environment = QProcessEnvironment.systemEnvironment()
    # La salida se decodifica como UTF-8; sin esto Windows usa cp1252 y rompe las tildes.
    environment.insert("PYTHONIOENCODING", "utf-8")
    environment.insert("PYTHONUTF8", "1")
    return environment


def _process_output_bytes(value: object) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, QByteArray):
        return bytes(value.data())
    raise TypeError(f"Unsupported process output type: {type(value).__name__}")


class DownloadRunner(QObject):
    started = Signal()
    progressChanged = Signal(object)
    schoolsReceived = Signal(object)
    completed = Signal(str, int, int, int)
    failed = Signal(str, str)
    cancelled = Signal()
    warning = Signal(str, str)

    def __init__(
        self,
        checkpoint_gateway: CheckpointGateway | None = None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._checkpoint_gateway = checkpoint_gateway
        self._output_parser = DownloadOutputParser()
        self._process = QProcess(self)
        self._process.readyReadStandardError.connect(self._read_process_output)
        self._process.readyReadStandardOutput.connect(self._read_process_output)
        self._process.finished.connect(self._download_finished)
        self._process.errorOccurred.connect(self._process_error)
        self._timeout_timer = QTimer(self)
        self._timeout_timer.setSingleShot(True)
        self._timeout_timer.timeout.connect(self._stop_timed_out_download)
        self._termination_timer = QTimer(self)
        self._termination_timer.setSingleShot(True)
        self._termination_timer.timeout.connect(self._force_stop_process)
        self._working_directory = Path(__file__).resolve().parents[2]
        self._frozen = getattr(sys, "frozen", False)
        self._staging_directory: Path | None = None
        self._staging_path: Path | None = None
        self._snapshot_path: Path | None = None
        self._import_thread: _SnapshotImportThread | None = None
        self._import_cancel = threading.Event()
        self._started_monotonic = 0.0
        self._process_log = ""
        self._progress_buffers = {"stdout": "", "stderr": ""}
        self._decoders = {
            name: codecs.getincrementaldecoder("utf-8")(errors="strict")
            for name in ("stdout", "stderr")
        }
        self._protocol_error: str | None = None
        self._worker_completed = False
        self._worker_error: str | None = None
        self._download_total: int | None = None
        self._records_received = 0
        self._pages_received = 0
        self._download_timed_out = False
        self._is_database_update = False
        self._checkpoint_directory: Path | None = None
        self._download_timeout_ms = DOWNLOAD_TIMEOUT_MS
        self._cancel_requested = False
        self._shutting_down = False
        self._running = False

    def start(
        self,
        output_path: Path,
        filter_sets: list[SchoolFilters],
        *,
        purpose: DownloadPurpose,
    ):
        if self._running or self._process.state() != QProcess.ProcessState.NotRunning:
            self.failed.emit("Extracción en curso", "Ya hay una extracción activa.")
            return

        self._is_database_update = purpose == "database_update"
        self._checkpoint_directory = None
        cleanup_error = self._cleanup_staging()
        if cleanup_error:
            self.failed.emit(
                "No se pudieron limpiar archivos temporales",
                cleanup_error,
            )
            return

        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            self._staging_directory = Path(
                tempfile.mkdtemp(prefix=".eduescale-", dir=output_path.parent)
            )
        except OSError as error:
            self.failed.emit(
                (
                    "No se puede preparar la descarga de la base"
                    if self._is_database_update
                    else "No se puede preparar el archivo Excel"
                ),
                str(error),
            )
            return

        staging_path = self._staging_directory / "colegios.sqlite3"
        self._staging_path = staging_path
        self._snapshot_path = self._staging_directory / f"colegios{SNAPSHOT_EXTENSION}"
        self._import_cancel.clear()
        self._started_monotonic = time.monotonic()
        self._process_log = ""
        self._progress_buffers = {"stdout": "", "stderr": ""}
        self._decoders = {
            name: codecs.getincrementaldecoder("utf-8")(errors="strict")
            for name in ("stdout", "stderr")
        }
        self._protocol_error = None
        self._worker_completed = False
        self._worker_error = None
        self._download_total = None
        self._records_received = 0
        self._pages_received = 0
        self._download_timed_out = False
        self._download_timeout_ms = (
            DATABASE_DOWNLOAD_TIMEOUT_MS
            if self._is_database_update
            else DOWNLOAD_TIMEOUT_MS
        )
        self._cancel_requested = False
        self._shutting_down = False
        worker_arguments = [
            "--output",
            str(self._snapshot_path),
            "--filters-json",
            json.dumps(
                [filters.model_dump(mode="json") for filters in filter_sets],
                separators=(",", ":"),
            ),
        ]
        if self._is_database_update:
            if self._checkpoint_gateway is None:
                self._fail(
                    "No se pudo preparar la descarga de la base",
                    "No está configurado el servicio de seguimiento de la descarga.",
                )
                return
            try:
                (
                    self._checkpoint_directory,
                    fingerprint,
                ) = self._checkpoint_gateway.prepare(output_path, filter_sets)
            except (OSError, ValueError) as error:
                self._fail("No se pudo preparar la descarga de la base", str(error))
                return
            worker_arguments.extend(
                [
                    "--checkpoint-dir",
                    str(self._checkpoint_directory),
                    "--checkpoint-fingerprint",
                    fingerprint,
                ]
            )
        self._process.setProcessEnvironment(download_process_environment())

        program, *command_arguments = downloader_command()
        arguments = [*command_arguments, *worker_arguments]
        if self._frozen:
            worker_path = Path(program)
            if not worker_path.is_file():
                self._fail(
                    "No se encontró el ejecutable de extracción",
                    f"Se esperaba encontrar el worker junto a la aplicación:\n{worker_path}",
                )
                return
            working_directory = self._staging_directory
        else:
            working_directory = self._working_directory

        self._running = True
        self._process.setWorkingDirectory(str(working_directory))
        self._process.start(program, arguments)
        self._timeout_timer.start(self._download_timeout_ms)
        self.started.emit()

    def cancel(self):
        if not self._running or self._cancel_requested:
            return
        self._cancel_requested = True
        self._timeout_timer.stop()
        if self._import_thread is not None:
            self._import_cancel.set()
        else:
            self._request_process_stop()

    @Slot()
    def _read_process_output(self):
        streams = (
            ("stdout", _process_output_bytes(self._process.readAllStandardOutput())),
            ("stderr", _process_output_bytes(self._process.readAllStandardError())),
        )
        for stream_name, chunk in streams:
            try:
                text = self._decoders[stream_name].decode(chunk)
            except UnicodeDecodeError:
                self._decoders[stream_name].reset()
                self._protocol_error = "La salida del descargador no es UTF-8 válida."
                LOGGER.error("%s", self._protocol_error)
                self._request_process_stop()
                continue
            if text:
                self._process_log = (self._process_log + text)[-MAX_PROCESS_LOG_CHARS:]
            buffered_text = self._progress_buffers[stream_name] + text
            lines = buffered_text.split("\n")
            remainder = lines.pop()
            if len(remainder) > MAX_PROGRESS_LINE_CHARS and EVENT_MARKER in remainder:
                self._protocol_error = (
                    "El evento del descargador supera el límite permitido."
                )
                LOGGER.error("%s", self._protocol_error)
                self._request_process_stop()
            self._progress_buffers[stream_name] = remainder[-MAX_PROGRESS_LINE_CHARS:]
            for line in lines:
                self._update_progress(line)
                self._log_process_line(stream_name, line)

    @staticmethod
    def _log_process_line(stream_name: str, line: str):
        line = line.strip()
        if not line:
            return
        if EVENT_MARKER in line:
            return
        if line.startswith("ERROR ") or " ERROR" in line:
            LOGGER.error("Extracción: %s", line)
        elif line.startswith("WARNING ") or " WARNING" in line:
            LOGGER.warning("Extracción: %s", line)
        elif stream_name == "stderr":
            LOGGER.info("Extracción: %s", line)
        else:
            LOGGER.debug("Extracción: %s", line)

    def _update_progress(self, line: str):
        try:
            event = self._output_parser.parse_line(line)
        except DownloadOutputParseError as error:
            LOGGER.error("%s", error)
            self._protocol_error = str(error)
            self._request_process_stop()
            return
        if event is None:
            return
        if self._worker_completed or self._worker_error is not None:
            self._protocol_error = "Se recibió un evento después de finalizar."
            self._request_process_stop()
            return

        if isinstance(event, SchoolBatch):
            self.schoolsReceived.emit(event.schools)
            LOGGER.info(
                "La extracción emitió %d colegios para el mapa.",
                len(event.schools),
            )
        elif isinstance(event, DownloadTotal):
            self._download_total = event.total
            self._emit_progress(
                ProgressMetrics(
                    received=0,
                    total=event.total,
                    unique=0,
                    pages=0,
                )
            )
        elif isinstance(event, ProgressMetrics):
            self._download_total = event.total
            self._emit_progress(event)
        elif isinstance(event, CompletedEvent):
            self._worker_completed = True
        elif isinstance(event, FailedEvent):
            self._worker_error = event.message or "El descargador informó un error."

    def _emit_progress(self, progress: ProgressMetrics):
        self._records_received = progress.unique
        self._pages_received = progress.pages
        self.progressChanged.emit(progress)

    @Slot(QProcess.ProcessError)
    def _process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self._timeout_timer.stop()
            self._termination_timer.stop()
            self._running = False
            details = (
                "No se pudo iniciar eduescale-downloader.exe. "
                "Mantén el worker junto al ejecutable de la interfaz."
                if self._frozen
                else "Verifica que las dependencias estén instaladas con «uv sync»."
            )
            self._fail(
                "No se pudo iniciar la extracción",
                f"{details}\n{self._process.errorString()}",
            )

    @Slot(int, QProcess.ExitStatus)
    def _download_finished(self, exit_code, exit_status):
        self._timeout_timer.stop()
        self._termination_timer.stop()
        self._read_process_output()
        for stream_name, remaining_text in self._progress_buffers.items():
            try:
                remaining_text += self._decoders[stream_name].decode(b"", final=True)
            except UnicodeDecodeError:
                self._protocol_error = "La salida del descargador no es UTF-8 válida."
                LOGGER.error("%s", self._protocol_error)
            if remaining_text:
                self._update_progress(remaining_text)
                self._log_process_line(stream_name, remaining_text)
            self._progress_buffers[stream_name] = ""
        if self._shutting_down:
            self._running = False
            cleanup_error = self._cleanup_staging()
            if cleanup_error:
                self.failed.emit(
                    "No se pudieron limpiar archivos temporales",
                    cleanup_error,
                )
            return
        if self._download_timed_out:
            self._running = False
            if self._is_database_update:
                timeout_minutes = self._download_timeout_ms // 60_000
                self._fail(
                    "Descarga detenida",
                    "La descarga completa de la base superó el límite de "
                    f"{timeout_minutes} minutos.",
                )
            else:
                self._fail(
                    "Extracción detenida",
                    "La extracción superó el límite de 15 minutos. "
                    "Prueba con una ubicación más específica.",
                )
        elif self._cancel_requested:
            self._running = False
            cleanup_error = self._cleanup_staging()
            self.cancelled.emit()
            if cleanup_error:
                self.warning.emit(
                    "No se pudieron limpiar archivos temporales",
                    cleanup_error,
                )
        elif self._protocol_error is not None:
            self._running = False
            self._fail("Error en el protocolo de descarga", self._protocol_error)
        elif self._worker_error is not None:
            self._running = False
            self._fail("Error de extracción", self._worker_error)
        elif exit_status != QProcess.ExitStatus.NormalExit or exit_code != 0:
            self._running = False
            details = self._process_log.strip() or "La extracción terminó con un error."
            self._fail("Error de extracción", details)
        elif not self._worker_completed:
            self._running = False
            self._fail(
                "Error en el protocolo de descarga",
                "El descargador terminó sin confirmar la finalización.",
            )
        else:
            try:
                staging_ready = (
                    self._snapshot_path is not None
                    and self._snapshot_path.is_file()
                    and self._snapshot_path.stat().st_size > 0
                )
            except OSError as error:
                self._running = False
                self._fail("No se pudieron validar los datos extraídos", str(error))
                return

            if not staging_ready:
                self._running = False
                if self._snapshot_path is None:
                    details = "No se preparó un archivo temporal para la extracción."
                else:
                    details = (
                        "La extracción terminó sin guardar los datos extraídos.\n"
                        f"Archivo temporal esperado: {self._snapshot_path}\n"
                        f"Código de salida: {exit_code}"
                    )
                self._fail("No se guardaron los datos", details)
                return

            if self._snapshot_path is None or self._staging_path is None:
                self._running = False
                self._fail("No se guardaron los datos", "Faltan rutas temporales.")
                return
            thread = _SnapshotImportThread(
                self._snapshot_path,
                self._staging_path,
                self._import_cancel,
                self._started_monotonic,
                self,
            )
            self._import_thread = thread
            thread.finished.connect(self._import_finished)
            thread.start()

    @Slot(int, int, int)
    def _import_completed(self, total: int, records: int, pages: int) -> None:
        if self._shutting_down:
            return
        self._running = False
        if self._cancel_requested:
            self._import_cancelled()
            return
        if self._staging_path is None:
            self._fail("No se guardaron los datos", "Falta la base temporal.")
            return
        self.completed.emit(str(self._staging_path), total, records, pages)

    @Slot(str)
    def _import_failed(self, details: str) -> None:
        if self._shutting_down:
            return
        self._running = False
        self._fail("No se pudieron importar los datos extraídos", details)

    @Slot()
    def _import_cancelled(self) -> None:
        if self._shutting_down:
            return
        self._running = False
        cleanup_error = self._cleanup_staging()
        self.cancelled.emit()
        if cleanup_error:
            self.warning.emit(
                "No se pudieron limpiar archivos temporales", cleanup_error
            )

    @Slot()
    def _import_finished(self) -> None:
        thread = self._import_thread
        self._import_thread = None
        if thread is None:
            return
        thread.deleteLater()
        if self._shutting_down:
            return
        if thread.was_cancelled or self._cancel_requested:
            self._import_cancelled()
        elif thread.error is not None:
            self._import_failed(thread.error)
        elif thread.result is not None:
            self._import_completed(*thread.result)
        else:
            self._import_failed("La importación terminó sin un resultado.")

    def _cleanup_staging(self) -> str | None:
        if self._staging_directory is None:
            return None
        for retry_delay in (*CLEANUP_RETRY_DELAYS_SECONDS, None):
            try:
                shutil.rmtree(self._staging_directory)
            except FileNotFoundError:
                break
            except OSError as error:
                if (
                    getattr(error, "winerror", None) not in {32, 33}
                    or retry_delay is None
                ):
                    return str(error)
                time.sleep(retry_delay)
            else:
                break
        self._staging_directory = None
        self._staging_path = None
        self._snapshot_path = None
        return None

    def _fail(self, title: str, details: str):
        cleanup_error = self._cleanup_staging()
        if cleanup_error:
            details = (
                f"{details}\nNo se pudieron limpiar los temporales: {cleanup_error}"
            )
        self.failed.emit(title, details)

    def complete_database_download(self) -> str | None:
        checkpoint_directory = self._checkpoint_directory
        if checkpoint_directory is None:
            return None
        if self._checkpoint_gateway is None:
            return "No está configurado el servicio de seguimiento de la descarga."
        error = self._checkpoint_gateway.complete(checkpoint_directory)
        if error:
            LOGGER.warning(
                "Could not remove completed download checkpoint %s: %s",
                checkpoint_directory,
                error,
            )
            return error
        self._checkpoint_directory = None
        return None

    def _request_process_stop(self):
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.terminate()
            self._termination_timer.start(PROCESS_TERMINATE_GRACE_MS)

    @Slot()
    def _force_stop_process(self):
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()

    @Slot()
    def _stop_timed_out_download(self):
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._download_timed_out = True
            self._request_process_stop()

    def shutdown(self):
        self._shutting_down = True
        self._timeout_timer.stop()
        self._termination_timer.stop()
        self._import_cancel.set()
        if self._import_thread is not None:
            self._import_thread.wait()
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.terminate()
            if not self._process.waitForFinished(PROCESS_TERMINATE_GRACE_MS):
                self._process.kill()
                if not self._process.waitForFinished(PROCESS_TERMINATE_GRACE_MS):
                    self.failed.emit(
                        "No se pudo detener la extracción",
                        self._process.errorString(),
                    )
        self._running = False
        cleanup_error = self._cleanup_staging()
        if cleanup_error:
            self.failed.emit(
                "No se pudieron limpiar archivos temporales",
                cleanup_error,
            )


class _SnapshotImportThread(QThread):
    def __init__(
        self,
        snapshot_path: Path,
        database_path: Path,
        cancel_event: threading.Event,
        started_monotonic: float,
        parent: QObject,
    ):
        super().__init__(parent)
        self._snapshot_path = snapshot_path
        self._database_path = database_path
        self._cancel_event = cancel_event
        self._started_monotonic = started_monotonic
        self.result: tuple[int, int, int] | None = None
        self.error: str | None = None
        self.was_cancelled = False

    def run(self) -> None:
        try:
            from eduescale.infrastructure.persistence.snapshot_import import (
                import_snapshot,
            )

            self.result = import_snapshot(
                self._snapshot_path,
                self._database_path,
                self._cancel_event.is_set,
                started_monotonic=self._started_monotonic,
            )
        except SearchCancelled:
            self.was_cancelled = True
        except Exception as error:
            LOGGER.exception("No se pudo importar el snapshot de la extracción.")
            self.error = str(error)
