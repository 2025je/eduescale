import json
import os
import sqlite3
from collections.abc import Callable
from pathlib import Path

from sqlalchemy import (
    MetaData,
    Table,
    func,
    insert,
    select,
)
from sqlalchemy.exc import SQLAlchemyError

from eduescale.application.errors import DataAccessError, SearchCancelled
from eduescale.domain.offline_search import LocalSearchFilter
from eduescale.infrastructure.persistence.local_database_filters import (
    _build_filter_clause,
    _matches_filters,
    _stored_search_key_variants,
)
from eduescale.infrastructure.persistence.local_database_metadata import (
    REQUIRED_RECORD_COLUMNS as _REQUIRED_RECORD_COLUMNS,
)
from eduescale.infrastructure.persistence.local_database_metadata import (
    read_local_database_metadata,
    validate_local_database,
    write_local_database_metadata,
)
from eduescale.infrastructure.persistence.local_database_summary import (
    summarize_local_database_by_location,
)
from eduescale.infrastructure.persistence.offline_database import (
    SEARCH_KEY_COLUMNS,
    create_database_engine,
    metadata,
    record_search_keys,
    records,
)

REQUIRED_RECORD_COLUMNS = _REQUIRED_RECORD_COLUMNS
SEARCH_BATCH_SIZE = 500
SCHOOL_MAP_BATCH_SIZE = 50
PROGRESS_INTERVAL = 100


def filter_local_database(
    source_path: Path,
    output_path: Path,
    filters: list[LocalSearchFilter],
    cancelled: Callable[[], bool],
    progress: Callable[[int, int, int], None],
    school_batch: Callable[[list[dict[str, object]]], None] | None = None,
) -> tuple[int, int]:
    if not filters:
        raise ValueError("Agrega al menos una combinación de filtros.")
    if source_path.resolve() == output_path.resolve():
        raise ValueError("La base de origen y el resultado local deben ser distintos.")
    validate_local_database(source_path)
    if (
        any(
            {"publica_directa", "publica_convenio"}.intersection(search.management)
            or set(search.level).difference({"primaria", "secundaria"})
            for search in filters
        )
        and read_local_database_metadata(source_path).get("schema_version") != "4"
    ):
        raise ValueError(
            "La base local no contiene todos los tipos de gestión y nivel. "
            "Descarga una base actualizada de ESCALE."
        )
    source_engine = create_database_engine(source_path, read_only=True)
    output_engine = create_database_engine(output_path)
    total_records = 0
    matched_records = 0
    processed_records = 0
    batch: list[dict[str, str]] = []
    school_records: list[dict[str, object]] = []
    try:
        source_records = Table("records", MetaData(), autoload_with=source_engine)
        source_columns = set(source_records.c.keys())
        has_search_keys = SEARCH_KEY_COLUMNS.issubset(source_columns)
        metadata.create_all(output_engine)
        with source_engine.connect() as source, output_engine.begin() as output:
            if cancelled():
                raise SearchCancelled
            if any(
                {"publica_directa", "publica_convenio"}.intersection(search.management)
                for search in filters
            ):
                missing_management = source.execute(
                    select(func.count())
                    .select_from(source_records)
                    .where(
                        source_records.c.management_key == "publica",
                        func.coalesce(
                            func.json_extract(
                                source_records.c.payload, "$.gestion_dependencia"
                            ),
                            "",
                        ).not_in(("A1", "A2", "A3", "A4")),
                    )
                ).scalar_one()
                if missing_management:
                    raise ValueError(
                        "La base local contiene colegios públicos sin tipo de gestión; "
                        "no se puede aplicar este filtro con seguridad."
                    )
            total_records = int(
                source.execute(
                    select(func.count()).select_from(source_records)
                ).scalar_one()
            )
            where_clause = None
            if has_search_keys:
                key_variants = _stored_search_key_variants(
                    source,
                    source_records,
                    filters,
                )
                where_clause = _build_filter_clause(
                    source_records,
                    filters,
                    key_variants,
                )
                matched_records = int(
                    source.execute(
                        select(func.count())
                        .select_from(source_records)
                        .where(where_clause)
                    ).scalar_one()
                )
                cursor = source.execute(
                    select(
                        source_records.c.region,
                        source_records.c.province,
                        source_records.c.district,
                        source_records.c.payload,
                        *(source_records.c[name] for name in SEARCH_KEY_COLUMNS),
                    ).where(where_clause)
                )
                for row in cursor.mappings():
                    if cancelled():
                        raise SearchCancelled
                    if school_batch is not None:
                        school_records.append(
                            _decode_school_payload(
                                row["payload"],
                                processed_records + 1,
                            )
                        )
                        if len(school_records) >= SCHOOL_MAP_BATCH_SIZE:
                            school_batch(school_records)
                            school_records = []
                    batch.append(dict(row))
                    processed_records += 1
                    if len(batch) >= SEARCH_BATCH_SIZE:
                        output.execute(insert(records), batch)
                        batch.clear()
                    if processed_records % PROGRESS_INTERVAL == 0:
                        progress(processed_records, total_records, matched_records)
            else:
                cursor = source.execute(
                    select(
                        source_records.c.region,
                        source_records.c.province,
                        source_records.c.district,
                        source_records.c.payload,
                    )
                )
                matched_records = 0
                for region, province, district, payload in cursor:
                    if cancelled():
                        raise SearchCancelled
                    if not isinstance(payload, str):
                        raise TypeError(
                            f"El registro {processed_records + 1} no contiene texto JSON."
                        )
                    record = _decode_school_payload(
                        payload,
                        processed_records + 1,
                    )
                    region_value = str(region or "")
                    province_value = str(province or "")
                    district_value = str(district or "")
                    if _matches_filters(
                        region_value,
                        province_value,
                        district_value,
                        record,
                        filters,
                    ):
                        batch.append(
                            {
                                "region": region_value,
                                "province": province_value,
                                "district": district_value,
                                "payload": payload,
                                **record_search_keys(
                                    region_value,
                                    province_value,
                                    district_value,
                                    record,
                                ),
                            }
                        )
                        matched_records += 1
                        if school_batch is not None:
                            school_records.append(record)
                            if len(school_records) >= SCHOOL_MAP_BATCH_SIZE:
                                school_batch(school_records)
                                school_records = []
                    processed_records += 1
                    if len(batch) >= SEARCH_BATCH_SIZE:
                        output.execute(insert(records), batch)
                        batch.clear()
                    if processed_records % PROGRESS_INTERVAL == 0:
                        progress(processed_records, total_records, matched_records)

            if batch:
                output.execute(insert(records), batch)
        if school_batch is not None and school_records:
            school_batch(school_records)
        progress(processed_records, total_records, matched_records)
        return total_records, matched_records
    finally:
        source_engine.dispose()
        output_engine.dispose()


def _decode_school_payload(payload: object, record_number: int) -> dict[str, object]:
    if not isinstance(payload, str):
        raise TypeError(f"El registro {record_number} no contiene texto JSON.")
    record = json.loads(payload)
    if not isinstance(record, dict):
        raise TypeError(f"El registro {record_number} no contiene un objeto JSON.")
    return record


class SqliteOfflineDatabaseRepository:
    def stream_schools(
        self,
        database_path: Path,
        cancelled: Callable[[], bool],
        school_batch: Callable[[list[dict[str, object]]], None],
    ) -> None:
        engine = create_database_engine(database_path, read_only=True)
        try:
            with engine.connect() as connection:
                cursor = connection.exec_driver_sql("SELECT payload FROM records")
                batch: list[dict[str, object]] = []
                for index, (payload,) in enumerate(cursor, start=1):
                    if cancelled():
                        raise SearchCancelled
                    batch.append(_decode_school_payload(payload, index))
                    if len(batch) >= SEARCH_BATCH_SIZE:
                        school_batch(batch)
                        batch = []
                if cancelled():
                    raise SearchCancelled
                if batch:
                    school_batch(batch)
        except (sqlite3.Error, SQLAlchemyError) as error:
            raise DataAccessError(str(error)) from error
        finally:
            engine.dispose()

    def inspect(
        self,
        database_path: Path,
    ) -> tuple[dict[str, str], list[tuple[str, str, str, int]]]:
        metadata = read_local_database_metadata(database_path)
        locations = summarize_local_database_by_location(database_path)
        return metadata, locations

    def validate(self, database_path: Path) -> None:
        validate_local_database(database_path)

    def read_metadata(self, database_path: Path) -> dict[str, str]:
        return read_local_database_metadata(database_path)

    def write_metadata(
        self,
        database_path: Path,
        *,
        updated_at: str,
        total_records: int,
        unique_records: int,
        pages: int,
    ) -> None:
        write_local_database_metadata(
            database_path,
            updated_at=updated_at,
            total_records=total_records,
            unique_records=unique_records,
            pages=pages,
        )

    def filter(
        self,
        source_path: Path,
        output_path: Path,
        filters: list[LocalSearchFilter],
        cancelled: Callable[[], bool],
        progress: Callable[[int, int, int], None],
        school_batch: Callable[[list[dict[str, object]]], None] | None = None,
    ) -> tuple[int, int]:
        try:
            return filter_local_database(
                source_path,
                output_path,
                filters,
                cancelled,
                progress,
                school_batch,
            )
        except (sqlite3.Error, SQLAlchemyError) as error:
            raise DataAccessError(str(error)) from error

    def publish(self, staged_path: Path, target_path: Path) -> None:
        os.replace(staged_path, target_path)
