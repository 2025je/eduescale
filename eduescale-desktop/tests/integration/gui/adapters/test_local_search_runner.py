import json
import sqlite3
from contextlib import closing
from threading import Event

from eduescale.application.errors import SearchCancelled
from eduescale.application.use_cases.offline_database import OfflineDatabaseUseCases
from eduescale.gui.adapters.local_database import LocalDatabaseSearchRunner
from eduescale.infrastructure.persistence.local_database import (
    LocalSearchFilter,
    SqliteOfflineDatabaseRepository,
)


def test_local_runner_streams_matching_schools_and_cleans_output(tmp_path, qtbot):
    source = tmp_path / "schools.sqlite3"
    with closing(sqlite3.connect(source)) as database, database:
        database.execute(
            "CREATE TABLE records "
            "(region TEXT, province TEXT, district TEXT, payload TEXT)"
        )
        database.executemany(
            "INSERT INTO records VALUES (?, ?, ?, ?)",
            [
                ("Lima", "Lima", "Lima", json.dumps({"nombre": "Lima"})),
                ("Loreto", "Maynas", "Iquitos", json.dumps({"nombre": "Iquitos"})),
            ],
        )
    runner = LocalDatabaseSearchRunner(
        OfflineDatabaseUseCases(SqliteOfflineDatabaseRepository())
    )
    completed, failures, batches, progress = [], [], [], []
    runner.completed.connect(lambda *args: completed.append(args))
    runner.failed.connect(lambda *args: failures.append(args))
    runner.schoolsReceived.connect(batches.append)
    runner.progressChanged.connect(progress.append)
    temporary_directory = None
    try:
        with qtbot.waitSignal(runner.completed, timeout=10000) as completed_signal:
            runner.start(source, [LocalSearchFilter(region="Lima")])
        temporary_directory = runner._temporary_directory
        qtbot.waitUntil(lambda: runner._worker is None, timeout=10000)
        assert not failures
        assert len(completed) == 1
        assert completed_signal.args == list(completed[0])
        path, total, matched, pages = completed[0]
        assert (total, matched, pages) == (2, 1, 0)
        assert [school["nombre"] for batch in batches for school in batch] == ["Lima"]
        assert progress[-1].unique == 1
        with closing(sqlite3.connect(path)) as output:
            assert output.execute("SELECT COUNT(*) FROM records").fetchone()[0] == 1
    finally:
        runner.shutdown()
    assert not runner._temporary_directory
    assert temporary_directory is not None
    assert not temporary_directory.exists()


def test_local_runner_prevents_duplicate_search_and_cancels(tmp_path, qtbot):
    entered, release = Event(), Event()

    class BlockingSearch:
        def search(self, source, output, filters, cancelled, progress, school_batch):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("test search did not release")
            if cancelled():
                raise SearchCancelled
            return (0, 0)

    runner = LocalDatabaseSearchRunner(BlockingSearch())
    failures, cancelled = [], []
    runner.failed.connect(lambda *args: failures.append(args))
    runner.cancelled.connect(lambda: cancelled.append(True))
    try:
        runner.start(tmp_path / "source.sqlite3", [])
        qtbot.waitUntil(entered.is_set, timeout=5000)
        with qtbot.waitSignal(runner.failed, timeout=5000) as failed_signal:
            runner.start(tmp_path / "source.sqlite3", [])
        assert failures and failures[0][0] == "Búsqueda en curso"
        assert failed_signal.args == list(failures[0])
        runner.cancel()
        with qtbot.waitSignal(runner.cancelled, timeout=10000):
            release.set()
        qtbot.waitUntil(lambda: runner._worker is None, timeout=10000)
        assert cancelled == [True]
    finally:
        release.set()
        runner.shutdown()


def test_local_runner_reports_invalid_database(tmp_path, qtbot):
    runner = LocalDatabaseSearchRunner(
        OfflineDatabaseUseCases(SqliteOfflineDatabaseRepository())
    )
    failures = []
    runner.failed.connect(lambda *args: failures.append(args))
    try:
        with qtbot.waitSignal(runner.failed, timeout=10000) as failed_signal:
            runner.start(tmp_path / "missing.sqlite3", [])
        qtbot.waitUntil(lambda: runner._worker is None, timeout=10000)
        assert len(failures) == 1
        assert failed_signal.args == list(failures[0])
        assert failures[0][0] == "Error en la base offline"
        assert failures[0][1]
    finally:
        runner.shutdown()
