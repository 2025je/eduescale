import json
import sqlite3
from collections.abc import Generator
from dataclasses import dataclass

from eduescale.application.schools.school_map import LEVEL_ORDER, school_id_for_record


@dataclass(frozen=True)
class MultiLevelSchool:
    region: str
    province: str
    district: str
    local_code: str
    name: str
    management: str
    levels: tuple[str, ...]


def multi_level_schools(database: sqlite3.Connection) -> Generator[MultiLevelSchool]:
    database.execute(
        """
        CREATE TEMP TABLE export_school_levels (
            school_id TEXT NOT NULL,
            level TEXT NOT NULL,
            region TEXT NOT NULL,
            province TEXT NOT NULL,
            district TEXT NOT NULL,
            local_code TEXT NOT NULL,
            name TEXT NOT NULL,
            management TEXT NOT NULL,
            PRIMARY KEY (school_id, level)
        ) WITHOUT ROWID
        """
    )
    try:
        for region, province, district, payload in database.execute(
            "SELECT region, province, district, payload FROM records"
        ):
            item = json.loads(payload)
            code = item.get("codigo_local")
            if not isinstance(code, str) or not code.strip():
                continue
            level = item.get("nivel")
            if level not in LEVEL_ORDER:
                raise ValueError(f"Nivel educativo no admitido: {level!r}.")
            identity = {
                **item,
                "region": region,
                "provincia": province,
                "distrito": district,
            }
            database.execute(
                "INSERT OR IGNORE INTO export_school_levels VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    school_id_for_record(identity),
                    level,
                    region,
                    province,
                    district,
                    code.strip(),
                    item["nombre"],
                    item.get("gestion") or "",
                ),
            )
        order = {level: index for index, level in enumerate(LEVEL_ORDER)}
        for (
            region,
            province,
            district,
            code,
            name,
            management,
            levels,
        ) in database.execute(
            """
            SELECT region, province, district, local_code, name, management,
                   json_group_array(level)
            FROM export_school_levels
            GROUP BY school_id
            HAVING COUNT(*) > 1
            ORDER BY region COLLATE NOCASE, province COLLATE NOCASE,
                     district COLLATE NOCASE, name COLLATE NOCASE, local_code, school_id
            """
        ):
            yield MultiLevelSchool(
                region,
                province,
                district,
                code,
                name,
                management,
                tuple(sorted(json.loads(levels), key=order.__getitem__)),
            )
    finally:
        database.execute("DROP TABLE export_school_levels")
