from eduescale.gui.models.school_table import SchoolTableModel

SCHOOL = {
    "schoolId": "a",
    "codigoLocal": "0001",
    "nombre": "Colegio Uno",
    "niveles": ["primaria", "secundaria"],
    "gestion": "publica",
    "alumnos": 1200,
    "secciones": None,
    "departamento": "Loreto",
    "provincia": "Maynas",
    "distrito": "Iquitos",
    "direccion": "Av. Principal",
    "latitud": -3.7,
    "longitud": -73.2,
}


def _cells(model, row):
    return [model.index(row, column).data() for column in range(model.columnCount())]


def test_upsert_appends_new_schools_and_updates_existing_rows():
    model = SchoolTableModel()
    inserted = []
    changed = []
    model.rowsInserted.connect(lambda *_: inserted.append(model.rowCount()))
    model.dataChanged.connect(lambda *_: changed.append(True))

    model.upsert([SCHOOL, {**SCHOOL, "schoolId": "b", "nombre": "Colegio Dos"}])
    model.upsert([{**SCHOOL, "alumnos": 1500}])

    assert model.rowCount() == 2
    assert inserted == [2]
    assert changed == [True]
    assert _cells(model, 0) == [
        "Ver en mapa",
        "0001",
        "Colegio Uno",
        "Primaria, Secundaria",
        "Pública",
        "1,500",
        "",
        "Loreto",
        "Maynas",
        "Iquitos",
        "Av. Principal",
    ]
    assert model.schoolIdAt(1) == "b"
    assert model.schoolIdAt(5) == ""


def test_clear_empties_the_table():
    model = SchoolTableModel()
    model.upsert([SCHOOL])

    model.clear()

    assert model.rowCount() == 0
    assert model.schoolIdAt(0) == ""
