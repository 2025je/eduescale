import threading

from eduescale.application.errors import DataAccessError
from eduescale.gui.adapters.offline_map import OfflineMapRunner
from eduescale.infrastructure.persistence.school_spatial_index import SchoolSpatialIndex


def test_offline_map_discards_batches_from_cancelled_database(tmp_path, qtbot):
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
    runner.viewportReceived.connect(
        lambda values, exceeded: (batches.append(values), details.append(exceeded))
    )
    try:
        runner.set_viewport((-180, -90, 180, 90))
        runner.start(tmp_path / "first.sqlite3")
        qtbot.waitUntil(first_started.is_set, timeout=5000)
        with qtbot.waitSignal(runner.finished, timeout=5000):
            runner.start(tmp_path / "second.sqlite3")
            release_first.set()
        assert len(batches) == 1
        assert batches[0][0]["latitud"] == -3.7
        assert details == [False]
        assert batches[0][0]["nombre"] == "second.sqlite3"
    finally:
        release_first.set()
        runner.shutdown()


def test_offline_map_updates_marker_classification_across_batches(tmp_path, qtbot):
    class UseCases:
        def stream_schools(self, _path, _cancelled, batch):
            school = {
                "nombre": "Colegio",
                "codigo_local": "123",
                "latitud": -12.1,
                "longitud": -77.2,
                "gestion": "publica",
            }
            batch(
                [
                    {
                        **school,
                        "nivel": "primaria",
                        "gestion_dependencia": "A1",
                        "alumnos": 10,
                    }
                ]
            )
            batch(
                [
                    {
                        **school,
                        "nivel": "secundaria",
                        "gestion_dependencia": "A4",
                        "alumnos": 20,
                    }
                ]
            )
            batch([{**school, "nivel": "secundaria", "gestion_dependencia": "A4"}])

    runner = OfflineMapRunner(UseCases())
    details = []
    runner.viewportReceived.connect(lambda values, _exceeded: details.extend(values))
    try:
        runner.set_viewport((-180, -90, 180, 90))
        with qtbot.waitSignal(runner.finished, timeout=5000):
            runner.start(tmp_path / "schools.sqlite3")
        assert len(details) == 1
        assert details[0]["gestionTipo"] == "mixta"
        assert details[0]["nivelGlifos"] == "P · S"
        assert details[0]["alumnos"] == 30
        assert details[0]["niveles"] == ["primaria", "secundaria"]
    finally:
        runner.shutdown()


def test_offline_map_reports_database_errors(tmp_path, qtbot):
    class UseCases:
        def stream_schools(self, _path, _cancelled, _batch):
            raise DataAccessError("base dañada")

    runner = OfflineMapRunner(UseCases())
    errors = []
    runner.failed.connect(errors.append)
    try:
        with qtbot.waitSignal(runner.failed, timeout=5000) as signal:
            runner.start(tmp_path / "invalid.sqlite3")
        assert errors == ["base dañada"]
        assert signal.args == ["base dañada"]
    finally:
        runner.shutdown()


def test_offline_map_discards_obsolete_viewport(tmp_path, qtbot, monkeypatch):
    query_started = threading.Event()
    release_query = threading.Event()
    original_visible = SchoolSpatialIndex.visible

    def blocked_visible(index, bounds, limit, cancelled):
        if bounds[0] == -80:
            query_started.set()
            assert release_query.wait(5)
        return original_visible(index, bounds, limit, cancelled)

    monkeypatch.setattr(SchoolSpatialIndex, "visible", blocked_visible)

    class UseCases:
        def stream_schools(self, _path, _cancelled, batch):
            batch(
                [
                    {"codigo_local": "first", "longitud": -77, "latitud": -12},
                    {"codigo_local": "second", "longitud": -73, "latitud": -4},
                ]
            )

    runner = OfflineMapRunner(UseCases())
    received = []
    runner.viewportReceived.connect(
        lambda values, exceeded: received.append((values, exceeded))
    )
    try:
        runner.set_viewport((-80, -15, -75, -10))
        runner.start(tmp_path / "schools.sqlite3")
        qtbot.waitUntil(query_started.is_set, timeout=5000)
        with qtbot.waitSignal(runner.finished, timeout=5000):
            runner.set_viewport((-74, -5, -72, -3))
            release_query.set()
        assert len(received) == 1
        assert received[0][0][0]["codigoLocal"] == "second"
        assert not received[0][1]
    finally:
        release_query.set()
        runner.shutdown()


def test_offline_map_requeries_viewport_when_limit_changes(tmp_path, qtbot):
    class UseCases:
        def stream_schools(self, _path, _cancelled, batch):
            batch(
                [
                    {"codigo_local": "first", "longitud": -77, "latitud": -12},
                    {"codigo_local": "second", "longitud": -76, "latitud": -11},
                ]
            )

    runner = OfflineMapRunner(UseCases())
    exceeded_states = []
    runner.viewportReceived.connect(
        lambda _values, exceeded: exceeded_states.append(exceeded)
    )
    try:
        runner.set_limit(1)
        runner.set_viewport((-80, -15, -70, -5))
        with qtbot.waitSignal(runner.finished, timeout=5000):
            runner.start(tmp_path / "schools.sqlite3")
        assert exceeded_states == [True]
        with qtbot.waitSignal(runner.finished, timeout=5000):
            runner.set_limit(5)
        assert exceeded_states == [True, False]
    finally:
        runner.shutdown()
