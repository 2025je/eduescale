import sqlite3
import threading
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import duckdb


class AnalysisCancelled(Exception):
    pass


@dataclass(frozen=True)
class AnalyticsSummary:
    total: int
    departments: list[tuple[str, int]]
    management: list[tuple[str, int]]
    levels: list[tuple[str, int]]


def analyze_dataset(
    path: Path,
    cancelled: threading.Event,
    on_progress: Callable[[int, int, bool], None] | None = None,
) -> AnalyticsSummary:
    if cancelled.is_set():
        raise AnalysisCancelled
    uri = f"{path.resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as source:
        source.execute("BEGIN")
        count_row = source.execute("SELECT count(*) FROM records").fetchone()
        if count_row is None:
            raise ValueError("No se pudo contar los registros de la base.")
        total = int(count_row[0])
        rows = source.execute("SELECT region, payload FROM records")
        processed = 0
        if on_progress is not None:
            on_progress(processed, total, False)
        with closing(
            duckdb.connect(
                ":memory:",
                config={
                    "enable_external_access": "false",
                    "autoinstall_known_extensions": "false",
                    "autoload_known_extensions": "false",
                },
            )
        ) as analysis:
            analysis.execute("CREATE TABLE schools (region VARCHAR, payload VARCHAR)")
            while True:
                if cancelled.is_set():
                    raise AnalysisCancelled
                batch = rows.fetchmany(5000)
                if not batch:
                    break
                if any(
                    not isinstance(region, str) or not isinstance(payload, str)
                    for region, payload in batch
                ):
                    raise ValueError("La base contiene registros no válidos.")
                analysis.execute(
                    "INSERT INTO schools SELECT unnest(?::VARCHAR[]), unnest(?::VARCHAR[])",
                    [[row[0] for row in batch], [row[1] for row in batch]],
                )
                processed += len(batch)
                if on_progress is not None:
                    on_progress(processed, total, False)
            if cancelled.is_set():
                raise AnalysisCancelled
            if on_progress is not None:
                on_progress(processed, total, True)

            def grouped(expression: str) -> list[tuple[str, int]]:
                result = analysis.execute(
                    f"SELECT COALESCE(NULLIF(TRIM({expression}), ''), 'Sin dato') "
                    "AS label, count(*) AS total FROM schools "
                    "GROUP BY label ORDER BY total DESC, label"
                ).fetchall()
                if cancelled.is_set():
                    raise AnalysisCancelled
                return [(str(label), int(total)) for label, total in result]

            return AnalyticsSummary(
                total=total,
                departments=grouped("region"),
                management=grouped("json_extract_string(payload, '$.gestion')"),
                levels=grouped("json_extract_string(payload, '$.nivel')"),
            )
