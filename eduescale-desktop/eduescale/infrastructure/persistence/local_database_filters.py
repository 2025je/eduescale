from sqlalchemy import Table, and_, func, or_, select, true
from sqlalchemy.engine import Connection
from sqlalchemy.sql.elements import ColumnElement

from eduescale.domain.offline_search import LocalSearchFilter
from eduescale.domain.search_text import (
    normalize_search_text,
    normalize_search_text_legacy,
)


def _stored_search_key_variants(
    connection: Connection,
    records_table: Table,
    filters: list[LocalSearchFilter],
) -> dict[tuple[str, str], tuple[str, ...]]:
    requested_values: dict[str, set[str]] = {}
    for search in filters:
        for column_name, value in (
            ("region_key", search.region),
            ("province_key", search.province),
            ("district_key", search.district),
        ):
            if value:
                requested_values.setdefault(column_name, set()).add(value)
        for column_name, selected_values in (
            ("management_key", search.management),
            ("level_key", search.level),
        ):
            for value in selected_values:
                requested_values.setdefault(column_name, set()).add(value)

    variants_by_value: dict[tuple[str, str], tuple[str, ...]] = {}
    for column_name, requested_for_column in requested_values.items():
        column = records_table.c[column_name]
        normalized_values: dict[str, list[str]] = {}
        for stored_value in connection.execute(select(column).distinct()).scalars():
            if isinstance(stored_value, str):
                normalized_values.setdefault(
                    normalize_search_text(stored_value),
                    [],
                ).append(stored_value)
        for value in requested_for_column:
            variants = (
                *_search_key_variants(value),
                *normalized_values.get(normalize_search_text(value), ()),
            )
            variants_by_value[(column_name, value)] = tuple(dict.fromkeys(variants))
    return variants_by_value


def _build_filter_clause(
    records_table: Table,
    filters: list[LocalSearchFilter],
    variants_by_value: dict[tuple[str, str], tuple[str, ...]],
):
    filter_groups = []

    def variants(column_name: str, value: str) -> tuple[str, ...]:
        return variants_by_value.get(
            (column_name, value),
            _search_key_variants(value),
        )

    for search in filters:
        conditions: list[ColumnElement[bool]] = []
        if search.region:
            conditions.append(
                records_table.c.region_key.in_(variants("region_key", search.region))
            )
        if search.province:
            conditions.append(
                records_table.c.province_key.in_(
                    variants("province_key", search.province)
                )
            )
        if search.district:
            conditions.append(
                records_table.c.district_key.in_(
                    variants("district_key", search.district)
                )
            )
        if search.management:
            management_conditions: list[ColumnElement[bool]] = []
            general = [
                value
                for value in search.management
                if value not in {"publica_directa", "publica_convenio"}
            ]
            if general:
                management_conditions.append(
                    records_table.c.management_key.in_(
                        [
                            key
                            for value in general
                            for key in variants("management_key", value)
                        ]
                    )
                )
            detail_codes: list[str] = []
            if "publica_directa" in search.management:
                detail_codes.extend(("A1", "A2", "A3"))
            if "publica_convenio" in search.management:
                detail_codes.append("A4")
            if detail_codes:
                management_conditions.append(
                    func.json_extract(
                        records_table.c.payload, "$.gestion_dependencia"
                    ).in_(detail_codes)
                )
            conditions.append(or_(*management_conditions))
        if search.level:
            conditions.append(
                records_table.c.level_key.in_(
                    [
                        key
                        for value in search.level
                        for key in variants("level_key", value)
                    ]
                )
            )
        filter_groups.append(and_(*conditions) if conditions else true())
    return or_(*filter_groups)


def _matches_filters(
    region: str,
    province: str,
    district: str,
    record: dict[str, object],
    filters: list[LocalSearchFilter],
) -> bool:
    normalized_region = _normalize_name(region)
    normalized_province = _normalize_name(province)
    normalized_district = _normalize_name(district)
    management = _normalize_name(str(record.get("gestion") or ""))
    level = _normalize_name(str(record.get("nivel") or ""))

    for search in filters:
        if search.region and normalized_region != _normalize_name(search.region):
            continue
        if search.province and normalized_province != _normalize_name(search.province):
            continue
        if search.district and normalized_district != _normalize_name(search.district):
            continue
        if search.management and management not in {
            _normalize_name(value) for value in search.management
        }:
            continue
        if search.level and level not in {
            _normalize_name(value) for value in search.level
        }:
            continue
        return True
    return False


def _normalize_name(value: str) -> str:
    return normalize_search_text(value)


def _search_key_variants(value: str) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            (normalize_search_text(value), normalize_search_text_legacy(value))
        )
    )
