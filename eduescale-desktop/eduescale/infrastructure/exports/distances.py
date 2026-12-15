import json
import sqlite3
from collections.abc import Generator

from eduescale.application.exports.options import ExportOptions
from eduescale.application.schools.school_map import (
    school_coordinates,
    school_id_for_record,
)
from eduescale.domain.travel_time import straight_line_seconds
from eduescale.infrastructure.routing.roads import RoadActorCache, road_metrics_many

DISTANCE_HEADERS = (
    "Departamento",
    "Provincia",
    "Distrito",
    "Colegio",
    "Código local",
    "Distancia (km)",
    "Estado",
)


def distance_rows(
    database: sqlite3.Connection, options: ExportOptions
) -> Generator[tuple[str, str, str, str, str, float | None, str]]:
    database.execute(
        """
        CREATE TEMP TABLE export_distances (
            school_id TEXT PRIMARY KEY, region TEXT, province TEXT, district TEXT,
            name TEXT, local_code TEXT, latitude REAL, longitude REAL,
            distance REAL, status TEXT NOT NULL
        ) WITHOUT ROWID
        """
    )
    try:
        for region, province, district, payload in database.execute(
            "SELECT region, province, district, payload FROM records"
        ):
            item = json.loads(payload)
            identity = {
                **item,
                "region": region,
                "provincia": province,
                "distrito": district,
            }
            point = school_coordinates(item)
            latitude, longitude = (point[1], point[0]) if point else (None, None)
            database.execute(
                """
                INSERT INTO export_distances VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
                ON CONFLICT(school_id) DO UPDATE SET
                    latitude=excluded.latitude, longitude=excluded.longitude,
                    status=excluded.status
                WHERE export_distances.latitude IS NULL AND excluded.latitude IS NOT NULL
                """,
                (
                    school_id_for_record(identity),
                    region,
                    province,
                    district,
                    item["nombre"],
                    item.get("codigo_local") or "",
                    latitude,
                    longitude,
                    "Pendiente" if point else "Sin coordenadas",
                ),
            )
        origin = (options.origin.latitud, options.origin.longitud)
        if options.distance == "road" and (
            options.road_graph is None or not options.road_graph.is_file()
        ):
            raise ValueError("Descarga la red vial antes de exportar por carretera.")
        cache = RoadActorCache() if options.distance == "road" else None
        cursor = database.execute(
            "SELECT school_id, latitude, longitude FROM export_distances WHERE latitude IS NOT NULL"
        )
        while batch := cursor.fetchmany(50):
            coordinates = [(latitude, longitude) for _, latitude, longitude in batch]
            distances: list[float | None]
            if options.distance == "straight":
                distances = [
                    straight_line_seconds(origin, point, 1) / 3600
                    for point in coordinates
                ]
            else:
                assert options.road_graph is not None
                results = road_metrics_many(
                    options.road_graph,
                    origin,
                    coordinates,
                    options.transport,
                    lambda: False,
                    cache=cache,
                )
                if len(results) != len(batch):
                    raise ValueError(
                        "El motor devolvió una cantidad incompleta de rutas."
                    )
                distances = []
                for point, result in zip(coordinates, results, strict=True):
                    if result is None and len(batch) > 1:
                        result = road_metrics_many(
                            options.road_graph,
                            origin,
                            [point],
                            options.transport,
                            lambda: False,
                            cache=cache,
                        )[0]
                    distances.append(result[0] if result is not None else None)
            database.executemany(
                "UPDATE export_distances SET distance=?, status=? WHERE school_id=?",
                [
                    (
                        distance,
                        "Disponible" if distance is not None else "Sin ruta vial",
                        row[0],
                    )
                    for row, distance in zip(batch, distances, strict=True)
                ],
            )
        yield from database.execute(
            """
            SELECT region, province, district, name, local_code, distance, status
            FROM export_distances
            ORDER BY distance IS NULL, distance, region COLLATE NOCASE,
                     province COLLATE NOCASE, district COLLATE NOCASE, name COLLATE NOCASE, school_id
            """
        )
    finally:
        database.execute("DROP TABLE export_distances")
