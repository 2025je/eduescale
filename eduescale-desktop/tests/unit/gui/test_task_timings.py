import json
import logging
from logging.handlers import RotatingFileHandler

from eduescale.gui.services import task_timings
from eduescale.gui.viewmodels.task_timings import TaskTimingsViewModel
from eduescale.infrastructure.runtime.logging_config import configure_logging


def test_timer_uses_monotonic_clock_and_finishes_once(monkeypatch, caplog):
    readings = iter([100.0, 101.23456])
    monkeypatch.setattr(task_timings, "perf_counter", lambda: next(readings))
    with caplog.at_level(logging.INFO, logger="eduescale.task_timings"):
        timer = task_timings.TaskTimer("Prueba")
        timer.finish("Cancelada")
        timer.finish("Completada")
    records = [r for r in caplog.records if r.name == "eduescale.task_timings"]
    assert len(records) == 1
    assert records[0].task_name == "Prueba"
    assert records[0].task_outcome == "Cancelada"
    assert records[0].task_duration_seconds == 1.235


def test_map_loads_track_independent_outcomes_and_shutdown(tmp_path, caplog):
    model = TaskTimingsViewModel(tmp_path)
    with caplog.at_level(logging.INFO, logger="eduescale.task_timings"):
        selection = model.startMapLoad(False)
        results = model.startMapLoad(True)
        model.finishMapLoad(results, True)
        model.finishMapLoad(results, False)
        model.shutdown()
        model.cancelMapLoad(selection)
    records = [r for r in caplog.records if r.name == "eduescale.task_timings"]
    assert [(r.task_name, r.task_outcome) for r in records] == [
        ("Cargar mapa de resultados", "Completada"),
        ("Cargar mapa de selección", "Cancelada"),
    ]


def test_timings_persist_in_actual_log_and_are_read_after_restart(tmp_path):
    logger = logging.getLogger("eduescale")
    original_level = logger.level
    log_path = configure_logging(tmp_path, console=False)
    handler = next(
        h
        for h in logger.handlers
        if isinstance(h, RotatingFileHandler) and h.baseFilename == str(log_path)
    )
    try:
        task_timings.TaskTimer("Operación de prueba").finish("Completada")
        first = TaskTimingsViewModel(tmp_path)
        first.refresh()
        second = TaskTimingsViewModel(tmp_path)
        second.refresh()
        assert "Operación de prueba" in first.content
        assert second.content == first.content
        assert "Completada" in second.content
    finally:
        logger.removeHandler(handler)
        handler.close()
        logger.setLevel(original_level)


def test_rotated_history_ignores_corrupt_entries_and_surfaces_read_error(tmp_path):
    def entry(name, duration):
        return json.dumps(
            {
                "logger": "eduescale.task_timings",
                "timestamp": "2026-01-01T00:00:00Z",
                "task_name": name,
                "task_outcome": "Fallida",
                "task_duration_seconds": duration,
            }
        )

    active = tmp_path / "eduescale.log"
    active.write_text(
        "\n".join(
            [
                entry("actual", 1.5),
                entry("infinito", float("inf")),
                entry("enorme", 10**400),
                "{invalid task_duration_seconds",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "eduescale.log.1").write_text(
        entry("anterior", 2) + "\n", encoding="utf-8"
    )
    model = TaskTimingsViewModel(tmp_path)
    model.refresh()
    assert model.content.index("actual") < model.content.index("anterior")
    assert "infinito" not in model.content and "enorme" not in model.content
    active.unlink()
    active.mkdir()
    model.refresh()
    assert model.error.startswith("No se pudieron leer los tiempos")


def test_history_limits_results_and_refreshes_when_logs_change(tmp_path):
    log = tmp_path / "eduescale.log"
    records = [
        json.dumps(
            {
                "logger": "eduescale.task_timings",
                "timestamp": "2026-01-01T00:00:00Z",
                "task_name": f"Tarea {index}",
                "task_outcome": "Completada",
                "task_duration_seconds": index,
            }
        )
        for index in range(510)
    ]
    log.write_text("\n".join(records) + "\n", encoding="utf-8")
    model = TaskTimingsViewModel(tmp_path)
    model.refresh()
    assert model.content.count("Completada") == 500
    assert "Tarea 509" in model.content
    assert "Tarea 9\n" not in model.content
    log.write_text("", encoding="utf-8")
    model.refresh()
    assert model.content == ""
