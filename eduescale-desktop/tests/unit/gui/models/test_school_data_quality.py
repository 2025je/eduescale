from eduescale.application.schools.data_quality import SchoolDataQuality
from eduescale.application.schools.school_map import SchoolMapState


def test_quality_counts_identical_records_and_unlocated_schools_across_batches():
    quality = SchoolDataQuality(check_duplicates=True)
    schools = SchoolMapState()
    record = {
        "nombre": "Colegio",
        "codigo_local": "123",
        "nivel": "primaria",
        "longitud": None,
        "latitud": None,
    }

    def add(records):
        schools.add_batch(records)
        quality.add_records(records)
        quality.update_schools(schools.changed_schools)

    add([record, dict(reversed(list(record.items())))])
    assert quality.duplicate_records == 1
    assert quality.unlocated_schools == 1

    add([{**record, "nivel": "secundaria", "longitud": -77.0, "latitud": -12.0}])
    assert quality.duplicate_records == 1
    assert quality.unlocated_schools == 0

    add([{**record, "nombre": "Otro", "codigo_local": "456", "latitud": 91}])
    assert quality.unlocated_schools == 1
