import json
import sqlite3
from collections.abc import Callable
from pathlib import Path

from eduescale.application.errors import SearchCancelled
from eduescale.application.schools.school_map import (
    SchoolMapAccumulator,
    school_coordinates,
    school_id_for_record,
)


class SchoolSpatialIndex:
    def __init__(self, path: Path, *, create: bool = False):
        self._connection = sqlite3.connect(path)
        if create:
            self._connection.executescript(
                """
                CREATE TABLE schools (
                    id INTEGER PRIMARY KEY,
                    school_id TEXT NOT NULL UNIQUE,
                    longitude REAL,
                    latitude REAL
                );
                CREATE VIRTUAL TABLE school_positions USING rtree(
                    id, min_longitude, max_longitude, min_latitude, max_latitude
                );
                CREATE TABLE school_records (school_id TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE INDEX school_records_id ON school_records(school_id);
                """
            )

    def close(self) -> None:
        self._connection.close()

    def add_batch(self, records: list[dict[str, object]]) -> None:
        for record in records:
            school_id = school_id_for_record(record)
            self._connection.execute(
                "INSERT INTO schools(school_id) VALUES (?) ON CONFLICT DO NOTHING",
                (school_id,),
            )
            self._connection.execute(
                "INSERT INTO school_records VALUES (?, ?)",
                (school_id, json.dumps(record, ensure_ascii=False)),
            )
            coordinates = school_coordinates(record)
            if coordinates is not None:
                longitude, latitude = coordinates
                cursor = self._connection.execute(
                    "UPDATE schools SET longitude = ?, latitude = ? "
                    "WHERE school_id = ? AND longitude IS NULL",
                    (longitude, latitude, school_id),
                )
                if cursor.rowcount:
                    self._connection.execute(
                        "INSERT INTO school_positions "
                        "SELECT id, ?, ?, ?, ? FROM schools WHERE school_id = ?",
                        (longitude, longitude, latitude, latitude, school_id),
                    )

    def finish(self) -> None:
        self._connection.commit()

    def school_details(self, school_id: str) -> dict[str, object] | None:
        accumulator = SchoolMapAccumulator()
        records = self._connection.execute(
            "SELECT payload FROM school_records WHERE school_id = ? ORDER BY rowid",
            (school_id,),
        )
        while batch := records.fetchmany(500):
            accumulator.add_batch([json.loads(payload) for (payload,) in batch])
        return accumulator.school_details(school_id)

    def list_schools(self, offset: int, limit: int) -> list[dict[str, object]]:
        rows = self._connection.execute(
            "SELECT school_id FROM schools ORDER BY id LIMIT ? OFFSET ?",
            (limit, offset),
        )
        details = []
        for (school_id,) in rows:
            school = self.school_details(school_id)
            if school is None:
                raise ValueError(
                    f"No se encontraron registros para el colegio {school_id}."
                )
            details.append(school)
        return details

    def visible(
        self,
        bounds: tuple[float, float, float, float],
        limit: int,
        cancelled: Callable[[], bool],
    ) -> tuple[list[dict[str, object]], bool]:
        west, south, east, north = bounds
        width = east - west
        if width < 0 or south > north:
            raise ValueError("La extensión del mapa no es válida.")
        if width >= 360:
            ranges = [(-180.0, 180.0)]
        else:
            start = (west + 180) % 360 - 180
            end = start + width
            ranges = [(start, min(end, 180.0))]
            if end > 180:
                ranges.append((-180.0, end - 360))

        school_ids: list[str] = []
        for start, end in ranges:
            rows = self._connection.execute(
                """
                SELECT s.school_id FROM school_positions p
                JOIN schools s ON s.id = p.id
                WHERE p.max_longitude >= ? AND p.min_longitude <= ?
                  AND p.max_latitude >= ? AND p.min_latitude <= ?
                  AND s.longitude BETWEEN ? AND ? AND s.latitude BETWEEN ? AND ?
                LIMIT ?
                """,
                (
                    start,
                    end,
                    south,
                    north,
                    start,
                    end,
                    south,
                    north,
                    limit + 1 - len(school_ids),
                ),
            )
            school_ids.extend(row[0] for row in rows)
            if len(school_ids) > limit:
                return [], True

        details: list[dict[str, object]] = []
        for school_id in school_ids:
            if cancelled():
                raise SearchCancelled()
            accumulator = SchoolMapAccumulator()
            records = self._connection.execute(
                "SELECT payload FROM school_records WHERE school_id = ? ORDER BY rowid",
                (school_id,),
            )
            while batch := records.fetchmany(500):
                if cancelled():
                    raise SearchCancelled()
                accumulator.add_batch([json.loads(payload) for (payload,) in batch])
            details.extend(accumulator.last_changed)
        return details, False
