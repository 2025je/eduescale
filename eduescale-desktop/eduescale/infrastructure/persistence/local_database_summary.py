import sqlite3
import unicodedata
from pathlib import Path

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from eduescale.application.errors import DataAccessError
from eduescale.domain.location_names import canonical_department_name
from eduescale.infrastructure.persistence.offline_database import create_database_engine


def _spanish_sort_key(
    value: str,
) -> tuple[tuple[int, ...], tuple[tuple[int, int], ...]]:
    primary: list[int] = []
    accents: list[tuple[int, int]] = []
    for character in unicodedata.normalize("NFD", value.casefold()):
        if unicodedata.combining(character):
            if character == "\u0303" and primary and primary[-1] == ord("n") * 2:
                primary[-1] += 1
            elif primary:
                accents.append((len(primary) - 1, ord(character)))
            continue
        primary.append(ord(character) * 2)
    return tuple(primary), tuple(accents)


def summarize_local_database_by_location(
    database_path: Path,
) -> list[tuple[str, str, str, int]]:
    engine = create_database_engine(database_path, read_only=True)
    try:
        records_table = Table("records", MetaData(), autoload_with=engine)
        region = func.coalesce(records_table.c.region, "Departamento no identificado")
        province = func.coalesce(records_table.c.province, "Provincia no identificada")
        district = func.coalesce(records_table.c.district, "Distrito no identificado")
        statement = select(
            region.label("region"),
            province.label("province"),
            district.label("district"),
            func.count().label("schools"),
        ).group_by(region, province, district)
        with engine.connect() as connection:
            location_counts: dict[tuple[str, str, str], int] = {}
            for row in connection.execute(statement):
                location = (
                    canonical_department_name(str(row.region)),
                    str(row.province),
                    str(row.district),
                )
                location_counts[location] = location_counts.get(location, 0) + int(
                    row.schools
                )
        locations = [
            (*location, schools) for location, schools in location_counts.items()
        ]
        return sorted(
            locations,
            key=lambda row: tuple(_spanish_sort_key(value) for value in row[:3]),
        )
    except (sqlite3.Error, SQLAlchemyError) as error:
        raise DataAccessError(str(error)) from error
    finally:
        engine.dispose()
