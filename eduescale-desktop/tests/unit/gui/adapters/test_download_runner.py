import sys
from pathlib import Path

import pytest
from eduescale_contracts.events import (
    EVENT_MARKER,
    CompletedEvent,
    ProgressEvent,
    SchoolBatchEvent,
    TotalEvent,
    encode_event,
)
from eduescale_contracts.schools import SchoolFilters, SchoolRecord
from eduescale_contracts.snapshot import SnapshotWriter
from PySide6.QtCore import QCoreApplication, QProcess

from eduescale.application.export_policy import android_data_path
from eduescale.gui.adapters import download_runner as download_runner_module
from eduescale.gui.adapters.download_runner import (
    DATABASE_DOWNLOAD_TIMEOUT_MS,
    DOWNLOAD_TIMEOUT_MS,
    MAX_PROCESS_LOG_CHARS,
    MAX_PROGRESS_LINE_CHARS,
    DownloadRunner,
)
from eduescale.gui.contracts.ports import (
    DownloadRunnerPort,
    OfflineDatabaseDownloadPort,
)
from eduescale.gui.services.progress import ProgressMetrics
from eduescale.infrastructure.runtime.downloader_process import downloader_command


@pytest.fixture
def application():
    return QCoreApplication.instance() or QCoreApplication([])


class FakeProcess:
    def __init__(self):
        self._state = QProcess.ProcessState.NotRunning
        self.program = None
        self.output_path = None
        self.terminate_requested = False
        self.kill_requested = False
        self.stdout_chunk = b""
        self.stderr_chunk = b""

    def state(self):
        return self._state

    def setProcessEnvironment(self, _environment):
        pass

    def setWorkingDirectory(self, _working_directory):
        pass

    def start(self, program, arguments):
        self.program = program
        self._state = QProcess.ProcessState.Running
        self.output_path = Path(arguments[arguments.index("--output") + 1])
        with self.output_path.open("wb") as stream:
            writer = SnapshotWriter(stream, [SchoolFilters()])
            writer.finish(
                source_total=0,
                source_received=0,
                accepted_records=0,
                pages=0,
                retried=0,
                resumed=0,
            )

    def readAllStandardOutput(self):
        chunk = self.stdout_chunk
        self.stdout_chunk = b""
        return chunk

    def readAllStandardError(self):
        chunk = self.stderr_chunk
        self.stderr_chunk = b""
        return chunk

    def terminate(self):
        self.terminate_requested = True

    def kill(self):
        self.kill_requested = True

    def waitForFinished(self, _timeout):
        self._state = QProcess.ProcessState.NotRunning
        return True


def _replace_process(runner):
    process = FakeProcess()
    runner._process = process
    return process


def test_frozen_windows_runner_initializes_without_qprocess_modifier(
    mocker, application
):
    mocker.patch.object(sys, "frozen", True, create=True)
    mocker.patch.object(sys, "platform", "win32")

    runner = DownloadRunner()
    try:
        assert runner._frozen
    finally:
        runner.shutdown()
    assert application is not None


def test_download_runner_satisfies_split_runner_ports(application):
    runner = DownloadRunner()

    try:
        assert isinstance(runner, DownloadRunnerPort)
        assert isinstance(runner, OfflineDatabaseDownloadPort)
    finally:
        runner.shutdown()
    assert application is not None


def test_frozen_windows_runner_uses_onedir_downloader(tmp_path, mocker, application):
    distribution_directory = tmp_path / "dist"
    worker_directory = distribution_directory / "eduescale-downloader"
    worker_directory.mkdir(parents=True)
    gui_executable = distribution_directory / "eduescale-gui.exe"
    gui_executable.touch()
    worker_executable = worker_directory / "eduescale-downloader.exe"
    worker_executable.touch()
    mocker.patch.object(sys, "frozen", True, create=True)
    mocker.patch.object(sys, "platform", "win32")
    mocker.patch.object(sys, "executable", str(gui_executable))

    runner = DownloadRunner()
    process = _replace_process(runner)

    try:
        runner.start(
            tmp_path / "schools.xlsx",
            [SchoolFilters(management=("publica",), level=("primaria",))],
            purpose="online_search",
        )

        assert process.program == str(worker_executable)
        assert process.output_path.name == "colegios.eduescale-snapshot"
        assert downloader_command() == [str(worker_executable)]
    finally:
        runner.shutdown()
    assert application is not None


def test_runner_emits_structured_progress_metrics(application, qtbot):
    runner = DownloadRunner()
    progress = []
    runner.progressChanged.connect(progress.append)

    with qtbot.waitSignal(runner.progressChanged, timeout=5000) as signal:
        runner._update_progress(
            EVENT_MARKER
            + encode_event(
                ProgressEvent(
                    received=50,
                    total=100,
                    accepted=50,
                    unique=48,
                    pages=1,
                    resumed=0,
                    retried=0,
                    failed=1,
                )
            )
        )

    assert progress == [
        ProgressMetrics(
            received=50,
            total=100,
            unique=48,
            pages=1,
            failed=1,
            accepted=50,
        )
    ]
    assert signal.args == progress
    runner.shutdown()
    assert application is not None


def test_runner_emits_structured_live_school_batches(application, qtbot):
    runner = DownloadRunner()
    received = []
    runner.schoolsReceived.connect(received.extend)
    record = SchoolRecord(
        nombre="Colegio",
        direccion="",
        localidad="",
        cp="",
        turno="",
        alumnos=None,
        secciones=None,
        longitud=None,
        latitud=None,
        nivel="primaria",
    )

    with qtbot.waitSignal(runner.schoolsReceived, timeout=5000) as signal:
        runner._update_progress(
            EVENT_MARKER + encode_event(SchoolBatchEvent(schools=[record]))
        )

    assert received == [record.model_dump(mode="json")]
    assert signal.args == [received]
    assert runner._download_total is None
    runner.shutdown()
    assert application is not None


def test_database_update_uses_purpose_for_timeout_and_specific_message(
    tmp_path,
    application,
    qtbot,
):
    class FakeCheckpointGateway:
        def prepare(self, output_path, filters):
            return tmp_path / "checkpoint", "fingerprint"

        def complete(self, checkpoint_directory):
            return None

    runner = DownloadRunner(FakeCheckpointGateway())
    process = _replace_process(runner)
    failures = []
    runner.failed.connect(lambda title, details: failures.append((title, details)))

    try:
        runner.start(
            tmp_path / "offline.xlsx",
            [SchoolFilters()],
            purpose="database_update",
        )
        assert runner._is_database_update
        assert runner._download_timeout_ms == DATABASE_DOWNLOAD_TIMEOUT_MS

        runner._download_timed_out = True
        process._state = QProcess.ProcessState.NotRunning
        with qtbot.waitSignal(runner.failed, timeout=5000) as signal:
            runner._download_finished(-1, QProcess.ExitStatus.CrashExit)

        assert failures == [
            (
                "Descarga detenida",
                "La descarga completa de la base superó el límite de 60 minutos.",
            )
        ]
        assert signal.args == list(failures[0])
    finally:
        runner.shutdown()
    assert application is not None


def test_online_search_does_not_infer_database_update_from_extension(
    tmp_path,
    application,
):
    class FakeCheckpointGateway:
        def __init__(self):
            self.prepare_requests = []

        def prepare(self, output_path, filters):
            self.prepare_requests.append((output_path, filters))
            return tmp_path / "checkpoint", "fingerprint"

        def complete(self, _checkpoint_directory):
            return None

    checkpoint_gateway = FakeCheckpointGateway()
    runner = DownloadRunner(checkpoint_gateway)
    _replace_process(runner)

    try:
        runner.start(
            tmp_path / "schools.sqlite3",
            [SchoolFilters()],
            purpose="online_search",
        )

        assert not runner._is_database_update
        assert runner._download_timeout_ms == DOWNLOAD_TIMEOUT_MS
        assert checkpoint_gateway.prepare_requests == []
    finally:
        runner.shutdown()
    assert application is not None


def test_cleanup_retries_transient_windows_file_locks(
    tmp_path,
    mocker,
    application,
):
    runner = DownloadRunner()
    staging_directory = tmp_path / ".eduescale-locked"
    staging_directory.mkdir()
    runner._staging_directory = staging_directory
    runner._staging_path = staging_directory / "colegios.sqlite3"
    original_rmtree = download_runner_module.shutil.rmtree
    attempts = 0
    delays = []

    def rmtree_with_transient_lock(path):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            error = OSError("file is being used")
            error.winerror = 32
            raise error
        original_rmtree(path)

    mocker.patch.object(
        download_runner_module.shutil, "rmtree", rmtree_with_transient_lock
    )
    mocker.patch.object(download_runner_module.time, "sleep", delays.append)

    try:
        assert runner._cleanup_staging() is None
        assert attempts == 2
        assert delays == [0.1]
        assert not staging_directory.exists()
    finally:
        runner.shutdown()
    assert application is not None


def test_runner_bounds_process_log_and_partial_progress_buffer(application):
    runner = DownloadRunner()
    process = _replace_process(runner)
    process.stdout_chunk = b"x" * (
        MAX_PROCESS_LOG_CHARS + MAX_PROGRESS_LINE_CHARS + 100
    )

    runner._read_process_output()

    assert len(runner._process_log) <= MAX_PROCESS_LOG_CHARS
    assert len(runner._progress_buffers["stdout"]) <= MAX_PROGRESS_LINE_CHARS
    runner.shutdown()
    assert application is not None


def test_runner_completes_download_without_exporting_files(
    tmp_path, application, qtbot
):
    output_path = tmp_path / "schools.xlsx"
    android_path = android_data_path(output_path)
    output_path.write_bytes(b"previous workbook")
    android_path.write_bytes(b"previous EduEscale data")
    runner = DownloadRunner()
    process = _replace_process(runner)
    completed = []
    runner.completed.connect(lambda *args: completed.append(args))

    try:
        runner.start(
            output_path,
            [SchoolFilters(management=("publica",), level=("primaria",))],
            purpose="online_search",
        )
        staging_directory = runner._staging_directory
        assert output_path.read_bytes() == b"previous workbook"
        assert android_path.read_bytes() == b"previous EduEscale data"
        assert process.output_path is not None and process.output_path.is_file()

        process._state = QProcess.ProcessState.NotRunning
        process.stderr_chunk = (
            f"INFO {EVENT_MARKER}{encode_event(CompletedEvent())}\n".encode()
        )
        with qtbot.waitSignal(runner.completed, timeout=5000) as signal:
            runner._download_finished(0, QProcess.ExitStatus.NormalExit)

        assert output_path.read_bytes() == b"previous workbook"
        assert android_path.read_bytes() == b"previous EduEscale data"
        assert staging_directory is not None and staging_directory.is_dir()
        assert process.output_path is not None and process.output_path.is_file()
        assert completed == [(str(staging_directory / "colegios.sqlite3"), 0, 0, 0)]
        assert signal.args == list(completed[0])
    finally:
        runner.shutdown()
    assert application is not None


def test_runner_cancels_without_replacing_existing_excel(tmp_path, application, qtbot):
    output_path = tmp_path / "schools.xlsx"
    android_path = android_data_path(output_path)
    output_path.write_bytes(b"previous workbook")
    android_path.write_bytes(b"previous EduEscale data")
    runner = DownloadRunner()
    process = _replace_process(runner)
    cancelled = []
    runner.cancelled.connect(lambda: cancelled.append(True))

    try:
        runner.start(
            output_path,
            [SchoolFilters(management=("publica",), level=("primaria",))],
            purpose="online_search",
        )
        staging_directory = runner._staging_directory

        runner.cancel()
        assert process.terminate_requested
        assert not process.kill_requested
        runner._force_stop_process()
        assert process.kill_requested
        process._state = QProcess.ProcessState.NotRunning
        with qtbot.waitSignal(runner.cancelled, timeout=5000):
            runner._download_finished(-1, QProcess.ExitStatus.CrashExit)

        assert cancelled == [True]
        assert output_path.read_bytes() == b"previous workbook"
        assert android_path.read_bytes() == b"previous EduEscale data"
        assert staging_directory is not None and not staging_directory.exists()
    finally:
        runner.shutdown()
    assert application is not None


def test_runner_rejects_missing_dataset_without_replacing_exports(
    tmp_path, application, qtbot
):
    output_path = tmp_path / "schools.xlsx"
    android_path = android_data_path(output_path)
    output_path.write_bytes(b"previous workbook")
    android_path.write_bytes(b"previous EduEscale data")
    runner = DownloadRunner()
    process = _replace_process(runner)
    failures = []
    runner.failed.connect(lambda title, details: failures.append((title, details)))

    try:
        runner.start(
            output_path,
            [SchoolFilters(management=("publica",), level=("primaria",))],
            purpose="online_search",
        )
        assert runner._snapshot_path is not None
        runner._snapshot_path.unlink()
        process._state = QProcess.ProcessState.NotRunning
        process.stderr_chunk = (
            f"INFO {EVENT_MARKER}{encode_event(CompletedEvent())}\n".encode()
        )
        with qtbot.waitSignal(runner.failed, timeout=5000) as signal:
            runner._download_finished(0, QProcess.ExitStatus.NormalExit)

        assert failures and failures[0][0] == "No se guardaron los datos"
        assert signal.args == list(failures[0])
        assert output_path.read_bytes() == b"previous workbook"
        assert android_path.read_bytes() == b"previous EduEscale data"
    finally:
        runner.shutdown()
    assert application is not None


def test_runner_rejects_corrupted_snapshot(tmp_path, application, qtbot):
    output_path = tmp_path / "schools.xlsx"
    output_path.write_bytes(b"previous")
    runner = DownloadRunner()
    process = _replace_process(runner)
    try:
        runner.start(output_path, [SchoolFilters()], purpose="online_search")
        assert process.output_path is not None
        process.output_path.write_bytes(b'{"type":"header"}\n')
        process._state = QProcess.ProcessState.NotRunning
        process.stderr_chunk = (
            f"INFO {EVENT_MARKER}{encode_event(CompletedEvent())}\n".encode()
        )
        with qtbot.waitSignal(runner.failed, timeout=5000) as signal:
            runner._download_finished(0, QProcess.ExitStatus.NormalExit)
        assert signal.args[0] == "No se pudieron importar los datos extraídos"
        assert output_path.read_bytes() == b"previous"
    finally:
        runner.shutdown()
    assert application is not None


def test_runner_rejects_missing_terminal_event(tmp_path, application, qtbot):
    runner = DownloadRunner()
    process = _replace_process(runner)
    try:
        runner.start(
            tmp_path / "schools.xlsx", [SchoolFilters()], purpose="online_search"
        )
        process._state = QProcess.ProcessState.NotRunning
        with qtbot.waitSignal(runner.failed, timeout=5000) as signal:
            runner._download_finished(0, QProcess.ExitStatus.NormalExit)
        assert signal.args[0] == "Error en el protocolo de descarga"
    finally:
        runner.shutdown()
    assert application is not None


def test_runner_preserves_utf8_split_across_process_chunks(tmp_path, application):
    runner = DownloadRunner()
    process = _replace_process(runner)
    received = []
    runner.schoolsReceived.connect(received.extend)
    record = SchoolRecord(
        nombre="Áncash",
        direccion="",
        localidad="",
        cp="",
        turno="",
        alumnos=None,
        secciones=None,
        longitud=None,
        latitud=None,
        nivel="primaria",
    )
    line = f"INFO {EVENT_MARKER}{encode_event(SchoolBatchEvent(schools=[record]))}\n".encode()
    split = line.index(b"\xc3\x81") + 1
    try:
        runner.start(
            tmp_path / "schools.xlsx", [SchoolFilters()], purpose="online_search"
        )
        process.stderr_chunk = line[:split]
        runner._read_process_output()
        process.stderr_chunk = line[split:]
        runner._read_process_output()
        assert received[0]["nombre"] == "Áncash"
    finally:
        runner.shutdown()
    assert application is not None


@pytest.mark.parametrize("gateway_error", [None, "checkpoint locked"])
def test_database_update_requires_working_checkpoint_gateway(
    tmp_path, mocker, application, gateway_error, qtbot
):
    gateway = None
    if gateway_error:
        gateway = mocker.Mock()
        gateway.prepare.side_effect = OSError(gateway_error)
    runner = DownloadRunner(gateway)
    process = _replace_process(runner)
    failures = []
    runner.failed.connect(lambda *args: failures.append(args))
    try:
        with qtbot.waitSignal(runner.failed, timeout=5000) as signal:
            runner.start(
                tmp_path / "offline.sqlite3",
                [SchoolFilters()],
                purpose="database_update",
            )
        assert failures[0][0] == "No se pudo preparar la descarga de la base"
        assert (gateway_error or "servicio de seguimiento") in failures[0][1]
        assert signal.args == list(failures[0])
        assert process.program is None
        assert runner._staging_directory is None
        assert not list(tmp_path.glob(".eduescale-*"))
    finally:
        runner.shutdown()


def test_runner_rejects_duplicate_start_and_reports_process_failure(
    tmp_path, application, qtbot
):
    runner = DownloadRunner()
    process = _replace_process(runner)
    failures = []
    runner.failed.connect(lambda *args: failures.append(args))
    try:
        runner.start(tmp_path / "one.xlsx", [SchoolFilters()], purpose="online_search")
        staging = runner._staging_directory
        with qtbot.waitSignal(runner.failed, timeout=5000):
            runner.start(
                tmp_path / "two.xlsx", [SchoolFilters()], purpose="online_search"
            )
        assert failures[0][0] == "Extracción en curso"
        assert runner._staging_directory == staging

        process.stderr_chunk = b"ERROR request failed\n"
        process._state = QProcess.ProcessState.NotRunning
        with qtbot.waitSignal(runner.failed, timeout=5000):
            runner._download_finished(1, QProcess.ExitStatus.NormalExit)
        assert failures[1][0] == "Error de extracción"
        assert "request failed" in failures[1][1]
        assert staging is not None and not staging.exists()
    finally:
        runner.shutdown()


def test_runner_reports_failed_process_start(tmp_path, mocker, application, qtbot):
    runner = DownloadRunner()
    process = _replace_process(runner)
    mocker.patch.object(
        process, "errorString", return_value="no executable", create=True
    )
    failures = []
    runner.failed.connect(lambda *args: failures.append(args))
    try:
        runner.start(
            tmp_path / "schools.xlsx", [SchoolFilters()], purpose="online_search"
        )
        staging = runner._staging_directory
        process._state = QProcess.ProcessState.NotRunning
        with qtbot.waitSignal(runner.failed, timeout=5000) as signal:
            runner._process_error(QProcess.ProcessError.FailedToStart)
        assert failures[0][0] == "No se pudo iniciar la extracción"
        assert "no executable" in failures[0][1]
        assert signal.args == list(failures[0])
        assert staging is not None and not staging.exists()
    finally:
        runner.shutdown()


def test_runner_flushes_unterminated_progress_and_times_out(
    tmp_path, application, qtbot
):
    runner = DownloadRunner()
    process = _replace_process(runner)
    progress, failures = [], []
    runner.progressChanged.connect(progress.append)
    runner.failed.connect(lambda *args: failures.append(args))
    try:
        runner.start(
            tmp_path / "schools.xlsx", [SchoolFilters()], purpose="online_search"
        )
        process.stdout_chunk = (
            EVENT_MARKER + encode_event(TotalEvent(total=23))
        ).encode()
        runner._stop_timed_out_download()
        assert process.terminate_requested
        process._state = QProcess.ProcessState.NotRunning
        with qtbot.waitSignals(
            [runner.progressChanged, runner.failed], timeout=5000, order="strict"
        ):
            runner._download_finished(-1, QProcess.ExitStatus.CrashExit)
        assert progress[-1].total == 23
        assert failures[0][0] == "Extracción detenida"
        assert "15 minutos" in failures[0][1]
    finally:
        runner.shutdown()


def test_runner_preserves_checkpoint_on_completion_error(tmp_path, mocker, application):
    gateway = mocker.Mock()
    gateway.complete.side_effect = ["locked", None]
    runner = DownloadRunner(gateway)
    runner._checkpoint_directory = tmp_path / "checkpoint"
    try:
        assert runner.complete_database_download() == "locked"
        assert runner._checkpoint_directory == tmp_path / "checkpoint"
        assert runner.complete_database_download() is None
        assert runner._checkpoint_directory is None
    finally:
        runner.shutdown()
