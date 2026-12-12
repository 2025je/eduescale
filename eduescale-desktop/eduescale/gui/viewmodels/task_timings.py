import json
import logging
import math
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from eduescale.gui.services.log_timestamps import local_log_timestamp
from eduescale.gui.services.task_timings import TaskTimer
from eduescale.infrastructure.runtime.logging_config import (
    LOG_BACKUP_COUNT,
    LOG_FILE_NAME,
)

LOGGER = logging.getLogger(__name__)
MAX_TIMINGS = 500
READ_CHUNK_BYTES = 64 * 1024


def _reverse_lines(path: Path):
    with path.open("rb") as stream:
        stream.seek(0, 2)
        position = stream.tell()
        remainder = b""
        while position:
            length = min(position, READ_CHUNK_BYTES)
            position -= length
            stream.seek(position)
            lines = (stream.read(length) + remainder).split(b"\n")
            remainder = lines.pop(0)
            yield from reversed(lines)
        if remainder:
            yield remainder


class TaskTimingsViewModel(QObject):
    contentChanged = Signal()

    def __init__(
        self,
        directory: Path,
        parent: QObject | None = None,
        *,
        file_name: str = LOG_FILE_NAME,
    ):
        super().__init__(parent)
        self._directory = directory
        self._file_name = file_name
        self._content = ""
        self._error = ""
        self._signature: tuple[tuple[int, int, int] | None, ...] | None = None
        self._active: dict[int, TaskTimer] = {}
        self._next_id = 0

    @Slot(bool, result=int)
    def startMapLoad(self, results: bool) -> int:
        self._next_id += 1
        self._active[self._next_id] = TaskTimer(
            "Cargar mapa de resultados" if results else "Cargar mapa de selección"
        )
        return self._next_id

    @Slot(int, bool)
    def finishMapLoad(self, task_id: int, success: bool) -> None:
        timer = self._active.pop(task_id, None)
        if timer is not None:
            timer.finish("Completada" if success else "Fallida")

    @Slot(int)
    def cancelMapLoad(self, task_id: int) -> None:
        timer = self._active.pop(task_id, None)
        if timer is not None:
            timer.finish("Cancelada")

    def shutdown(self) -> None:
        for timer in self._active.values():
            timer.finish("Cancelada")
        self._active.clear()

    @Property(str, notify=contentChanged)
    def content(self) -> str:
        return self._content

    @Property(str, notify=contentChanged)
    def error(self) -> str:
        return self._error

    @Slot()
    def refresh(self) -> None:
        paths = [self._directory / self._file_name] + [
            self._directory / f"{self._file_name}.{i}"
            for i in range(1, LOG_BACKUP_COUNT + 1)
        ]
        try:
            signature: list[tuple[int, int, int] | None] = []
            for path in paths:
                try:
                    stat = path.stat()
                except FileNotFoundError:
                    signature.append(None)
                else:
                    signature.append((stat.st_ino, stat.st_size, stat.st_mtime_ns))
            if tuple(signature) == self._signature and not self._error:
                return
            entries = []
            for path, state in zip(paths, signature):
                if state is None:
                    continue
                for line in _reverse_lines(path):
                    if b'"task_duration_seconds"' not in line:
                        continue
                    try:
                        record = json.loads(line)
                    except (ValueError, UnicodeDecodeError):
                        continue
                    if not isinstance(record, dict) or record.get("logger") != (
                        "eduescale.task_timings"
                    ):
                        continue
                    name = record.get("task_name")
                    outcome = record.get("task_outcome")
                    duration = record.get("task_duration_seconds")
                    timestamp = record.get("timestamp")
                    if (
                        not isinstance(name, str)
                        or outcome not in ("Completada", "Fallida", "Cancelada")
                        or not isinstance(duration, (int, float))
                        or isinstance(duration, bool)
                        or duration > 1e20
                        or (isinstance(duration, float) and not math.isfinite(duration))
                        or duration < 0
                        or not isinstance(timestamp, str)
                    ):
                        continue
                    entries.append(
                        f"{local_log_timestamp(timestamp)} · {outcome} · "
                        f"{duration:.3f} s\n{name}"
                    )
                    if len(entries) >= MAX_TIMINGS:
                        break
                if len(entries) >= MAX_TIMINGS:
                    break
            content = "\n\n".join(entries)
            self._signature = tuple(signature)
            error = ""
        except OSError as exc:
            LOGGER.warning("Could not read task timings: %s", exc)
            self._signature = None
            content = ""
            error = f"No se pudieron leer los tiempos: {exc}"
        if (content, error) != (self._content, self._error):
            self._content, self._error = content, error
            self.contentChanged.emit()
