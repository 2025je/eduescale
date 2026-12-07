import pytest

from eduescale.application.schools.school_map import SchoolMapAccumulator
from eduescale.gui.models.school_table import SchoolTableModel

SCHOOL_COUNT = 20_000
BATCH_SIZE = 500


def _records(count: int) -> list[dict[str, object]]:
    return [
        {
            "codigo_local": f"{index:07d}",
            "nombre": f"Colegio {index}",
            "direccion": f"Av. Principal {index}",
            "region": "Loreto",
            "provincia": "Maynas",
            "distrito": "Iquitos",
            "gestion": "publica",
            "nivel": "primaria",
            "turno": "Mañana",
            "alumnos": 100 + index % 400,
            "secciones": 4 + index % 8,
            "longitud": -73.2 + index * 1e-5,
            "latitud": -3.7 + index * 1e-5,
        }
        for index in range(count)
    ]


@pytest.fixture(scope="module")
def batches() -> list[list[dict[str, object]]]:
    records = _records(SCHOOL_COUNT)
    return [
        records[start : start + BATCH_SIZE]
        for start in range(0, len(records), BATCH_SIZE)
    ]


def test_accumulator_processes_download_batches(benchmark, batches):
    def run() -> int:
        accumulator = SchoolMapAccumulator()
        return sum(len(accumulator.add_batch(batch)) for batch in batches)

    assert benchmark(run) == SCHOOL_COUNT


def test_table_model_appends_download_batches(benchmark, batches):
    accumulator = SchoolMapAccumulator()
    changes = []
    for batch in batches:
        accumulator.add_batch(batch)
        changes.append(accumulator.last_changed)

    def run() -> int:
        model = SchoolTableModel()
        for changed in changes:
            model.upsert(changed)
        return model.rowCount()

    assert benchmark(run) == SCHOOL_COUNT


def test_table_model_updates_existing_rows(benchmark, batches):
    accumulator = SchoolMapAccumulator()
    model = SchoolTableModel()
    for batch in batches:
        accumulator.add_batch(batch)
        model.upsert(accumulator.last_changed)
    changed = accumulator.last_changed

    benchmark(model.upsert, changed)

    assert model.rowCount() == SCHOOL_COUNT
