import json
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QUrl

from eduescale.gui.services import saved_search_service
from eduescale.gui.services.saved_search_service import (
    PortableSavedSearchService,
    SavedSearchError,
)


@pytest.fixture
def service():
    districts = {
        "150101": {
            "district": "Lima",
            "province": "Lima",
            "department": "Lima",
            "provinceCode": "1501",
            "departmentCode": "15",
        },
        "130101": {
            "district": "Lima",
            "province": "Trujillo",
            "department": "La Libertad",
            "provinceCode": "1301",
            "departmentCode": "13",
        },
    }
    catalog = SimpleNamespace(
        district_metadata=districts,
        district_properties=districts.get,
        map_department_metadata={"15": {"name": "Lima"}, "13": {"name": "La Libertad"}},
        map_province_metadata={
            "1501": {"name": "Lima", "department": "Lima", "departmentCode": "15"},
            "1301": {
                "name": "Trujillo",
                "department": "La Libertad",
                "departmentCode": "13",
            },
        },
    )
    return PortableSavedSearchService(catalog)


def local_url(path):
    return QUrl.fromLocalFile(str(path)).toString()


@pytest.mark.parametrize(
    ("location", "expected_codes"),
    [
        ({"department": "  lima  "}, ("15", "", "")),
        ({"department": "LIMA", "province": "lima"}, ("15", "1501", "")),
        (
            {"department": "Lima", "province": "Lima", "district": "lima"},
            ("15", "1501", "150101"),
        ),
        ({"district_code": "150101"}, ("15", "1501", "150101")),
    ],
)
def test_load_resolves_names_and_codes(service, tmp_path, location, expected_codes):
    path = tmp_path / "search.json"
    path.write_text(
        json.dumps({"version": 2, "searches": [{"name": "Prueba", **location}]}),
        encoding="utf-8",
    )

    search = service.load(local_url(path))[0]
    assert (
        tuple(search[key] for key in ("regionCode", "provinceCode", "districtCode"))
        == expected_codes
    )


@pytest.mark.parametrize(
    ("location", "message"),
    [
        ({"district": "Lima"}, "distrito"),
        ({"province": "desconocida"}, "provincia"),
        ({"department": "desconocido"}, "departamento"),
        ({"province_code": "9999"}, "provincial no reconocido"),
        ({"department_code": "99"}, "departamental no reconocido"),
        ({"province_code": "1501", "department_code": "13"}, "no corresponde"),
        ({"district_code": "150101", "district": "Otro"}, "no coincide"),
    ],
)
def test_load_rejects_unresolved_or_inconsistent_locations(
    service, tmp_path, location, message
):
    path = tmp_path / "search.json"
    path.write_text(
        json.dumps({"version": 2, "searches": [{"name": "Prueba", **location}]}),
        encoding="utf-8",
    )

    with pytest.raises(SavedSearchError, match=message):
        service.load(local_url(path))


def test_save_and_load_version_two_filters(service, tmp_path):
    path = tmp_path / "search.json"
    search = {
        "name": "Convenio",
        "districtCode": "150101",
        "management": ["publica_convenio"],
        "level": ["inicial", "primaria"],
    }
    service.save(local_url(path), [search])
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == 2
    loaded = service.load(local_url(path))[0]
    assert loaded["management"] == "publica_convenio"
    assert loaded["level"] == "inicial,primaria"
    assert loaded["regionCode"] == "15"
    assert loaded["provinceCode"] == "1501"


def test_saved_search_io_rejects_invalid_paths_data_and_large_files(service, tmp_path):
    with pytest.raises(SavedSearchError, match="archivo JSON local"):
        service.load("https://example.com/search.json")
    with pytest.raises(SavedSearchError, match="archivo JSON local"):
        service.save("https://example.com/search.json", [{"name": "Prueba"}])
    with pytest.raises(SavedSearchError, match="formato no válido"):
        service.save(local_url(tmp_path / "saved.json"), ["invalid"])
    with pytest.raises(SavedSearchError) as invalid:
        service.save(local_url(tmp_path / "saved.json"), [{"name": ""}])
    assert invalid.value.title == "Búsquedas no válidas"
    with pytest.raises(SavedSearchError, match="No se pudo crear"):
        service.save(local_url(tmp_path / "missing" / "saved.json"), [{"name": "Test"}])
    with pytest.raises(SavedSearchError):
        service.load(local_url(tmp_path / "missing.json"))

    path = tmp_path / "large.json"
    path.write_bytes(b" " * (saved_search_service.MAX_SAVED_SEARCH_FILE_BYTES + 1))
    with pytest.raises(SavedSearchError, match="límite de 1 MiB"):
        service.load(local_url(path))


def test_failed_atomic_save_cancels_write(service, tmp_path, mocker):
    save_file = mocker.Mock()
    save_file.open.return_value = True
    save_file.write.return_value = 0
    save_file.errorString.return_value = "disco lleno"
    mocker.patch.object(saved_search_service, "QSaveFile", return_value=save_file)

    with pytest.raises(SavedSearchError, match="disco lleno"):
        service.save(local_url(tmp_path / "saved.json"), [{"name": "Prueba"}])
    save_file.cancelWriting.assert_called_once_with()
    save_file.commit.assert_not_called()
