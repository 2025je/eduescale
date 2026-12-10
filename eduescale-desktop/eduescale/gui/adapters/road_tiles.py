import itertools
import logging
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from eduescale.infrastructure.routing.roads import RoadActorCache, road_tile

LOGGER = logging.getLogger(__name__)


class RoadTileProvider(QObject):
    """Genera teselas de la red vial en un hilo propio, sin bloquear la interfaz."""

    finished = Signal(int, object)

    def __init__(self, graph: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._graph = graph
        self._cache = RoadActorCache()
        self._executor = ThreadPoolExecutor(1, thread_name_prefix="road-tiles")
        self._tokens = itertools.count(1)

    def request(self, z: int, x: int, y: int) -> int:
        """Pide una tesela; ``finished`` entrega ``bytes`` o ``None`` si falló."""
        token = next(self._tokens)
        future = self._executor.submit(self._load, z, x, y)
        future.add_done_callback(self._completed(token))
        return token

    def _completed(self, token: int) -> Callable[[Future[bytes | None]], None]:
        def done(future: Future[bytes | None]) -> None:
            if future.cancelled():
                self.finished.emit(token, None)
                return
            error = future.exception()
            if error is not None:
                LOGGER.warning("No se pudo generar la tesela vial: %s", error)
            self.finished.emit(token, None if error else future.result())

        return done

    def _load(self, z: int, x: int, y: int) -> bytes | None:
        if not self._graph.is_file():
            return None
        return road_tile(self._graph, z, x, y, self._cache)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=True, cancel_futures=True)
