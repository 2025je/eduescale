import sqlite3
import threading

from eduescale.gui.viewmodels.analytics import AnalyticsViewModel


def test_worker_reports_summary_and_invalid_database(tmp_path, qtbot):
    path = tmp_path / "results.sqlite"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE records (region TEXT, payload TEXT)")
        connection.execute(
            "INSERT INTO records VALUES (?, ?)",
            ("Lima", '{"gestion":"publica","nivel":"primaria"}'),
        )
    model = AnalyticsViewModel(tmp_path)
    try:
        model.start(path)
        qtbot.waitUntil(lambda: not model.running, timeout=10000)
        assert "Total de registros/ofertas: 1" in model.content
        assert "Lima: 1" in model.content
        model.start(tmp_path / "missing.sqlite")
        qtbot.waitUntil(lambda: not model.running, timeout=10000)
        assert model.error
        assert not model.content
    finally:
        model.shutdown()


def test_resource_errors_are_visible(tmp_path, monkeypatch, caplog):
    from eduescale.gui.viewmodels import analytics

    def fail(_path, _process):
        raise OSError("disk unavailable")

    monkeypatch.setattr(analytics, "read_resource_diagnostics", fail)
    model = AnalyticsViewModel(tmp_path)
    model.refreshResources()
    assert model.resourceError == "disk unavailable"
    assert not model.resources
    model.refreshResources()
    assert caplog.text.count("Could not read resource diagnostics.") == 1
    model.shutdown()


def test_resource_monitor_samples_process_cpu_and_memory(tmp_path, monkeypatch):
    from eduescale.gui.services.resource_diagnostics import ResourceDiagnostics
    from eduescale.gui.viewmodels import analytics

    class Process:
        def __init__(self):
            self.samples = iter([0.0, 147.3])

        def cpu_percent(self, interval):
            assert interval is None
            return next(self.samples)

    process = Process()

    def read(_path, current):
        assert current is process
        return ResourceDiagnostics(
            125 * 1024**2, 1024**3, 2 * 1024**3, 3 * 1024**3, 4 * 1024**3
        )

    monkeypatch.setattr(analytics.psutil, "Process", lambda: process)
    monkeypatch.setattr(analytics, "read_resource_diagnostics", read)
    model = AnalyticsViewModel(tmp_path)
    model.refreshResources()
    assert "CPU del proceso: calculando…" in model.resources
    assert "Memoria del proceso: 125.0 MiB" in model.resources
    model.refreshResources()
    assert "CPU del proceso: 147.3 % (100 % = un núcleo)" in model.resources
    model.stopResourceMonitoring()
    assert model._resource_process is None
    model.shutdown()


def test_cancelled_result_does_not_replace_later_result(tmp_path, qtbot, monkeypatch):
    from eduescale.gui.services.dataset_analytics import AnalyticsSummary
    from eduescale.gui.viewmodels import analytics

    entered = threading.Event()
    release = threading.Event()

    def analyze(path, cancelled, on_progress):
        if path.name == "first":
            entered.set()
            assert release.wait(5)
        return AnalyticsSummary(1, [(path.name, 1)], [], [])

    monkeypatch.setattr(analytics, "analyze_dataset", analyze)
    model = AnalyticsViewModel(tmp_path)
    try:
        model.start(tmp_path / "first")
        assert entered.wait(5)
        model.cancel()
        model.start(tmp_path / "second")
        release.set()
        qtbot.waitUntil(lambda: not model.running, timeout=10000)
        assert "second: 1" in model.content
        assert "first: 1" not in model.content
    finally:
        release.set()
        model.shutdown()


def test_analysis_reports_reading_and_aggregation_in_background(
    tmp_path, qtbot, monkeypatch
):
    from eduescale.gui.services.dataset_analytics import AnalyticsSummary
    from eduescale.gui.viewmodels import analytics

    release_reading = threading.Event()
    release_aggregation = threading.Event()

    def analyze(path, cancelled, on_progress):
        on_progress(2500, 10000, False)
        assert release_reading.wait(5)
        on_progress(10000, 10000, True)
        assert release_aggregation.wait(5)
        return AnalyticsSummary(10000, [], [], [])

    monkeypatch.setattr(analytics, "analyze_dataset", analyze)
    model = AnalyticsViewModel(tmp_path)
    try:
        model.start(tmp_path / "dataset")
        qtbot.waitUntil(
            lambda: "2,500 de 10,000" in model.progressMessage, timeout=5000
        )
        assert model.progress == 0.25
        assert not model.progressIndeterminate
        release_reading.set()
        qtbot.waitUntil(
            lambda: "Calculando totales" in model.progressMessage, timeout=5000
        )
        assert model.progressIndeterminate
        release_aggregation.set()
        qtbot.waitUntil(lambda: not model.running, timeout=5000)
        assert "Total de registros/ofertas: 10000" in model.content
    finally:
        release_reading.set()
        release_aggregation.set()
        model.shutdown()
