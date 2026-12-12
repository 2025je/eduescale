import json
import logging
import math
import threading
import unicodedata
from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot
from rapidfuzz import fuzz, process

LOGGER = logging.getLogger(__name__)


def _normalize(value: str) -> str:
    return "".join(
        character
        for character in unicodedata.normalize("NFD", value.casefold())
        if not unicodedata.combining(character)
    ).strip()


def search_candidates(
    query: str, candidates: list[dict[str, str]]
) -> list[dict[str, str]]:
    needle = _normalize(query)
    if len(needle) < 3:
        return []
    labels = [_normalize(candidate["label"]) for candidate in candidates]
    matches = process.extract(
        needle, labels, scorer=fuzz.WRatio, score_cutoff=75, limit=8
    )
    return [candidates[index] for _, _, index in matches]


class _SearchSignals(QObject):
    completed = Signal(str, str, str)
    failed = Signal(str, str, str)


class _SearchTask(QRunnable):
    def __init__(
        self,
        owner: str,
        query: str,
        raw: str,
        schools: list[dict[str, str]],
        signals: _SearchSignals,
        is_current: Callable[[str], bool],
    ):
        super().__init__()
        self.owner = owner
        self.query = query
        self.raw = raw
        self.schools = schools
        self.signals = signals
        self.is_current = is_current

    def run(self) -> None:
        if not self.is_current(self.owner):
            return
        try:
            data = json.loads(self.raw)
            if not isinstance(data, list):
                raise TypeError("Los candidatos de búsqueda no son una lista.")
            if not all(
                isinstance(item, dict)
                and all(
                    isinstance(item.get(key), str)
                    for key in ("level", "code", "label", "subtitle")
                )
                for item in data
            ):
                raise TypeError("Los candidatos de búsqueda no son válidos.")
            result = search_candidates(self.query, data + self.schools)
        except (ValueError, TypeError) as error:
            LOGGER.exception("Could not search map candidates.")
            if self.is_current(self.owner):
                self.signals.failed.emit(self.owner, self.query, str(error))
        else:
            if self.is_current(self.owner):
                self.signals.completed.emit(
                    self.owner, self.query, json.dumps(result, ensure_ascii=False)
                )


class MapFuzzySearch(QObject):
    completed = Signal(str, str, str)
    failed = Signal(str, str, str)
    indexChanged = Signal(str)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._signals = _SearchSignals(self)
        self._signals.completed.connect(self.completed)
        self._signals.failed.connect(self.failed)
        self._schools: dict[str, dict[str, dict[str, str]]] = {}
        self._latest: dict[str, str] = {}
        self._lock = threading.Lock()

    def _is_current(self, owner: str) -> bool:
        map_name, _, _ = owner.rpartition(":")
        with self._lock:
            return self._latest.get(map_name) == owner

    @Slot(str, str)
    def updateSchools(self, owner: str, raw: str) -> None:
        try:
            locations = json.loads(raw)
            if not isinstance(locations, list):
                raise TypeError("Las ubicaciones no son una lista.")
            schools = self._schools.setdefault(owner, {})
            for location in locations:
                if not isinstance(location, dict):
                    continue
                code = location.get("schoolId")
                longitude, latitude = location.get("longitud"), location.get("latitud")
                if not isinstance(code, str) or not code:
                    continue
                if (
                    not isinstance(longitude, (int, float))
                    or isinstance(longitude, bool)
                    or not isinstance(latitude, (int, float))
                    or isinstance(latitude, bool)
                    or not math.isfinite(longitude)
                    or not math.isfinite(latitude)
                    or abs(longitude) > 180
                    or abs(latitude) > 90
                ):
                    continue
                existing = schools.get(code)
                name = location.get("nombre")
                if name is None and existing:
                    name = existing["label"]
                schools[code] = {
                    "level": "school",
                    "code": code,
                    "label": str(name or ""),
                    "subtitle": "Colegio",
                }
            self.indexChanged.emit(owner)
        except (ValueError, TypeError):
            LOGGER.exception("Could not index map schools.")

    @Slot(str)
    def clearSchools(self, owner: str) -> None:
        if self._schools.pop(owner, None):
            self.indexChanged.emit(owner)

    @Slot(str, str)
    def removeSchools(self, owner: str, raw: str) -> None:
        try:
            ids = json.loads(raw)
            if not isinstance(ids, list) or not all(
                isinstance(item, str) for item in ids
            ):
                raise TypeError("Los identificadores no son una lista de cadenas.")
            schools = self._schools.get(owner, {})
            for code in ids:
                schools.pop(code, None)
            self.indexChanged.emit(owner)
        except (ValueError, TypeError):
            LOGGER.exception("Could not remove map schools from search index.")

    @Slot(str, str, str)
    def search(self, owner: str, query: str, candidates: str) -> None:
        map_name, _, _ = owner.rpartition(":")
        schools = list(self._schools.get(map_name, {}).values())
        with self._lock:
            self._latest[map_name] = owner
        self._pool.start(
            _SearchTask(
                owner, query, candidates, schools, self._signals, self._is_current
            )
        )

    def shutdown(self) -> None:
        with self._lock:
            self._latest.clear()
        self._pool.clear()
        self._pool.waitForDone()
