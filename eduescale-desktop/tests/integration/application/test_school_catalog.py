import json
import sqlite3

import pytest

from eduescale.application.errors import SearchCancelled
from eduescale.application.schools.get_school_details import GetSchoolDetails
from eduescale.application.schools.list_schools import ListSchools
from eduescale.application.schools.school_map import (
    SchoolMapState,
    school_id_for_record,
)
from eduescale.application.schools.search_schools import SearchSchools
from eduescale.infrastructure.persistence.local_database import (
    SqliteOfflineDatabaseRepository,
)
from eduescale.infrastructure.persistence.offline_school_catalog import (
    offline_school_catalog,
)
from eduescale.infrastructure.persistence.school_spatial_index import SchoolSpatialIndex


@pytest.mark.parametrize("source", ["results", "offline"])
def test_catalog_lists_and_finds_grouped_schools_without_coordinates(tmp_path, source):
    catalog = (
        SchoolMapState()
        if source == "results"
        else SchoolSpatialIndex(tmp_path / "index.sqlite", create=True)
    )
    record = {
        "codigo_local": "001",
        "nombre": "Colegio",
        "nivel": "primaria",
        "alumnos": 10,
        "turno": "Mañana",
    }
    other = {"codigo_local": "002", "nombre": "Otro"}
    try:
        catalog.add_batch([record, other])
        catalog.add_batch([{**record, "nivel": "secundaria", "alumnos": 20}])
        if source == "offline":
            catalog.finish()
        list_schools = ListSchools(catalog)
        details = GetSchoolDetails(catalog)
        school_id = school_id_for_record(record)
        first = list_schools.execute(0, 1)
        assert len(first) == 1
        assert first[0]["schoolId"] == school_id
        assert first[0]["niveles"] == ["primaria", "secundaria"]
        assert first[0]["alumnos"] == 30
        assert first[0]["longitud"] is None
        assert details.execute(school_id) == first[0]
        first[0]["turnos"].append("Modificado")
        assert details.execute(school_id)["turnos"] == ["Mañana"]
        assert list_schools.execute(1, 1)[0]["nombre"] == "Otro"
        assert list_schools.execute(2, 1) == []
        assert details.execute("missing") is None
        with pytest.raises(ValueError):
            list_schools.execute(0, 0)
        with pytest.raises(ValueError):
            details.execute("")
    finally:
        if source == "offline":
            catalog.close()


def test_search_school_preparation_routes_and_validates(tmp_path, mocker):
    online = mocker.Mock()
    offline = mocker.Mock()
    search = SearchSchools(online, offline)
    output = tmp_path / "out.xlsx"
    database = tmp_path / "schools.sqlite3"
    online_plan = search.prepare("online", output, [], None, None)
    assert online_plan.operation == "online_search"
    online_plan.start()
    online.start.assert_called_once_with(output, [], purpose="online_search")
    offline_plan = search.prepare("offline", output, [], database, [])
    assert offline_plan.operation == "offline_search"
    offline_plan.start()
    offline.start.assert_called_once_with(database, [])
    with pytest.raises(RuntimeError, match="incompleta"):
        search.prepare("offline", output, [], database, None)
    with pytest.raises(ValueError, match="Unknown"):
        search.prepare("invalid", output, [], database, [])


def test_offline_catalog_builds_from_database_and_cleans_up(tmp_path):
    database = tmp_path / "source.sqlite3"
    record = {"codigo_local": "001", "nombre": "Colegio", "nivel": "primaria"}
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE records (payload TEXT NOT NULL)")
        connection.execute("INSERT INTO records VALUES (?)", (json.dumps(record),))

    repository = SqliteOfflineDatabaseRepository()
    with offline_school_catalog(database, repository, lambda: False) as catalog:
        assert ListSchools(catalog).execute()[0]["nombre"] == "Colegio"
        assert (
            GetSchoolDetails(catalog).execute(school_id_for_record(record)) is not None
        )
    with pytest.raises(sqlite3.ProgrammingError):
        catalog.list_schools(0, 1)

    with (
        pytest.raises(SearchCancelled),
        offline_school_catalog(database, repository, lambda: True),
    ):
        pytest.fail("A cancelled catalog must not be published")
