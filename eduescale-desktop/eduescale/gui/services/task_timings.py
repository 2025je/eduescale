import logging
import threading
from time import perf_counter
from typing import Literal

TaskOutcome = Literal["Completada", "Fallida", "Cancelada"]
LOGGER = logging.getLogger("eduescale.task_timings")


class TaskTimer:
    def __init__(self, name: str):
        self._name = name
        self._started = perf_counter()
        self._finished = False
        self._lock = threading.Lock()

    def finish(self, outcome: TaskOutcome) -> None:
        with self._lock:
            if self._finished:
                return
            self._finished = True
            duration = perf_counter() - self._started
        LOGGER.info(
            "Task timing",
            extra={
                "task_name": self._name,
                "task_outcome": outcome,
                "task_duration_seconds": round(duration, 3),
            },
        )
