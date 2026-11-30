import sqlite3
from pathlib import Path

from sqlalchemy import MetaData, Table, func, insert, inspect, select
from sqlalchemy.exc import SQLAlchemyError

from eduescale.infrastructure.persistence.offline_database import (
    SEARCH_KEY_COLUMNS,
    create_database_engine,
    database_metadata,
)

REQUIRED_RECORD_COLUMNS = {"region", "province", "district", "payload"}


def validate_local_database(database_path: Path) -> None:
    if not database_path.is_file():
        raise ValueError(f"No existe la base de datos: {database_path}")
    engine = create_database_engine(database_path, read_only=True)
    try:
        inspector = inspect(engine)
        table_names = set(inspector.get_table_names())
        if "records" not in table_names:
            raise ValueError("La base no contiene la tabla records de EduEscale.")
        columns = {column["name"] for column in inspector.get_columns("records")}
        missing_columns = REQUIRED_RECORD_COLUMNS - columns
        if missing_columns:
            raise ValueError(
                "La tabla records no tiene las columnas requeridas: "
                + ", ".join(sorted(missing_columns))
                + "."
            )
        records_table = Table("records", MetaData(), autoload_with=engine)
        with engine.connect() as connection:
            integrity = connection.exec_driver_sql("PRAGMA quick_check").scalar_one()
            if integrity != "ok":
                raise ValueError(f"La base SQLite no pasó quick_check: {integrity}")
            record_count = int(
                connection.execute(
                    select(func.count()).select_from(records_table)
                ).scalar_one()
            )
            if "metadata" in table_names:
                metadata_columns = {
                    column["name"] for column in inspector.get_columns("metadata")
                }
                if {"key", "value"}.issubset(metadata_columns):
                    metadata_table = Table(
                        "metadata",
                        MetaData(),
                        autoload_with=engine,
                    )
                    stored_values = {
                        key: value
                        for key, value in connection.execute(
                            select(
                                metadata_table.c.key,
                                metadata_table.c.value,
                            )
                        )
                    }
                    schema_version = stored_values.get("schema_version")
                    if schema_version in {
                        "2",
                        "3",
                        "4",
                    } and not SEARCH_KEY_COLUMNS.issubset(columns):
                        raise ValueError(
                            "La versión de esquema de la base local no coincide "
                            "con sus columnas."
                        )
                    unique_records = stored_values.get("unique_records")
                    if (
                        unique_records is not None
                        and int(unique_records) != record_count
                    ):
                        raise ValueError(
                            "La cantidad de colegios no coincide con la metadata "
                            "de la base local."
                        )
                    total_records = stored_values.get("total_records")
                    if (
                        total_records is not None
                        and unique_records is not None
                        and int(total_records) < int(unique_records)
                    ):
                        raise ValueError(
                            "La cantidad total de resultados es menor que los "
                            "colegios almacenados."
                        )
                    pages = stored_values.get("pages")
                    verified_pages = stored_values.get("verified_pages")
                    if (
                        pages is not None
                        and verified_pages is not None
                        and int(pages) != int(verified_pages)
                    ):
                        raise ValueError(
                            "La cantidad de páginas no coincide con el diagnóstico "
                            "de integridad."
                        )
                    if int(stored_values.get("failed_pages", "0")) != 0:
                        raise ValueError(
                            "La base local contiene páginas fallidas y no se considera "
                            "completa."
                        )
                    for key in (
                        "download_duration_seconds",
                        "pages_retried",
                        "resumed_pages",
                        "verified_pages",
                    ):
                        value = stored_values.get(key)
                        if value is not None and int(value) < 0:
                            raise ValueError(
                                f"La metadata de la base contiene un valor negativo "
                                f"para {key}."
                            )
    except (sqlite3.Error, SQLAlchemyError) as error:
        raise ValueError(f"No se pudo leer la base de datos: {error}") from error
    finally:
        engine.dispose()


def read_local_database_metadata(database_path: Path) -> dict[str, str]:
    validate_local_database(database_path)
    engine = create_database_engine(database_path, read_only=True)
    try:
        inspector = inspect(engine)
        if "metadata" not in inspector.get_table_names():
            return {}
        columns = {column["name"] for column in inspector.get_columns("metadata")}
        if not {"key", "value"}.issubset(columns):
            raise ValueError("La tabla metadata de la base local no es válida.")
        table = Table("metadata", MetaData(), autoload_with=engine)
        values: dict[str, str] = {}
        with engine.connect() as connection:
            for key, value in connection.execute(select(table.c.key, table.c.value)):
                if not isinstance(key, str) or not isinstance(value, str):
                    raise TypeError("La tabla metadata de la base local no es válida.")
                values[key] = value
        return values
    except (sqlite3.Error, SQLAlchemyError) as error:
        raise ValueError(f"No se pudo leer la base de datos: {error}") from error
    finally:
        engine.dispose()


def write_local_database_metadata(
    database_path: Path,
    *,
    updated_at: str,
    total_records: int,
    unique_records: int,
    pages: int,
) -> None:
    engine = create_database_engine(database_path)
    try:
        database_metadata.create(engine, checkfirst=True)
        schema_columns = {
            column["name"] for column in inspect(engine).get_columns("records")
        }
        with engine.connect() as connection:
            existing_version = connection.execute(
                select(database_metadata.c.value).where(
                    database_metadata.c.key == "schema_version"
                )
            ).scalar_one_or_none()
        schema_version = (
            "4"
            if existing_version == "4"
            else "3"
            if SEARCH_KEY_COLUMNS.issubset(schema_columns)
            else "1"
        )
        with engine.begin() as connection:
            for key, value in (
                ("source", "ESCALE"),
                ("updated_at", updated_at),
                ("total_records", str(total_records)),
                ("unique_records", str(unique_records)),
                ("pages", str(pages)),
                ("schema_version", schema_version),
            ):
                connection.execute(
                    database_metadata.delete().where(database_metadata.c.key == key)
                )
                connection.execute(
                    insert(database_metadata).values(key=key, value=value)
                )
    except (sqlite3.Error, SQLAlchemyError) as error:
        raise ValueError(
            f"No se pudo guardar la metadata de la base: {error}"
        ) from error
    finally:
        engine.dispose()
