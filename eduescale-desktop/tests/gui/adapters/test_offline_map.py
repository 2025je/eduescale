import threading
import time

from PySide6.QtCore import QCoreApplication

from eduescale.application.errors import DataAccessError
from eduescale.gui.adapters.offline_map import OfflineMapRunner


def _wait_for(application, condition):
    deadline = time.monotonic() + 5
    while not condition() and time.monotonic() < deadline:
        application.processEvents()
        time.sleep(0.01)
    assert condition()


def test_offline_map_discards_batches_from_cancelled_database(tmp_path):
    application = QCoreApplication.instance() or QCoreApplication([])
    first_started = threading.Event()
    release_first = threading.Event()

    class UseCases:
        def stream_schools(self, path, _cancelled, batch):
            if path.name == "first.sqlite3":
                first_started.set()
                assert release_first.wait(5)
            batch(
                [
                    {
                        "nombre": path.name,
                        "codigo_local": path.name,
                        "latitud": -12.1 if path.name == "first.sqlite3" else -3.7,
                        "longitud": -77.2,
                    }
                ]
            )

    runner = OfflineMapRunner(UseCases())
    batches = []
    details = []
    runner.schoolsReceived.connect(batches.append)
    runner.detailsReceived.connect(details.append)
    try:
        runner.start(tmp_path / "first.sqlite3")
        assert first_started.wait(5)
        runner.start(tmp_path / "second.sqlite3")
        release_first.set()
        _wait_for(application, lambda: bool(batches))
        assert len(batches) == 1
        assert batches[0][0]["latitud"] == -3.7
        assert len(details) == 1
        assert details[0][0]["nombre"] == "second.sqlite3"
    finally:
        release_first.set()
        runner.shutdown()


def test_offline_map_updates_school_details_without_duplicate_points(tmp_path):
    application = QCoreApplication.instance() or QCoreApplication([])

    class UseCases:
        def stream_schools(self, _path, _cancelled, batch):
            school = {
                "nombre": "Colegio",
                "codigo_local": "123",
                "latitud": -12.1,
                "longitud": -77.2,
            }
            batch([{**school, "nivel": "primaria", "alumnos": 10}])
            batch([{**school, "nivel": "secundaria", "alumnos": 20}])

    runner = OfflineMapRunner(UseCases())
    points = []
    details = []
    runner.schoolsReceived.connect(points.extend)
    runner.detailsReceived.connect(details.extend)
    try:
        runner.start(tmp_path / "schools.sqlite3")
        _wait_for(application, lambda: len(details) == 2)
        assert len(points) == 1
        assert details[0]["alumnos"] == 10
        assert details[1]["schoolId"] == points[0]["schoolId"]
        assert details[1]["alumnos"] == 30
        assert details[1]["niveles"] == ["primaria", "secundaria"]
    finally:
        runner.shutdown()


def test_offline_map_reports_database_errors(tmp_path):
    application = QCoreApplication.instance() or QCoreApplication([])

    class UseCases:
        def stream_schools(self, _path, _cancelled, _batch):
            raise DataAccessError("base dañada")

    runner = OfflineMapRunner(UseCases())
    errors = []
    runner.failed.connect(errors.append)
    try:
        runner.start(tmp_path / "invalid.sqlite3")
        _wait_for(application, lambda: bool(errors))
        assert errors == ["base dañada"]
    finally:
        runner.shutdown()
