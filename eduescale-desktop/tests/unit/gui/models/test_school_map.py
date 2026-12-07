from eduescale.application.schools.school_map import (
    SchoolMapAccumulator,
    SchoolMapState,
)


def _record(**overrides):
    record = {
        "nombre": "Colegio Ejemplo",
        "direccion": "Av. Principal 123",
        "localidad": "Localidad",
        "cp": "Centro poblado",
        "turno": "Mañana",
        "alumnos": 10,
        "secciones": 2,
        "longitud": None,
        "latitud": None,
        "distrito": "Distrito",
        "provincia": "Provincia",
        "region": "Departamento",
        "gestion": "publica",
        "nivel": "primaria",
        "codigo_local": "000123",
    }
    return {**record, **overrides}


def test_groups_school_records_and_waits_for_valid_coordinates():
    accumulator = SchoolMapAccumulator()

    assert accumulator.add_batch([_record()]) == []

    schools = accumulator.add_batch(
        [
            _record(
                turno="Tarde",
                alumnos=20,
                secciones=3,
                longitud=-77.2,
                latitud=-12.1,
                nivel="secundaria",
            )
        ]
    )

    assert len(schools) == 1
    school = schools[0]
    assert school["codigoLocal"] == "000123"
    assert school["niveles"] == ["primaria", "secundaria"]
    assert school["turnos"] == ["Mañana", "Tarde"]
    assert school["alumnos"] == 30
    assert school["secciones"] == 5
    assert school["ofertaEducativa"] == [
        {
            "nivel": "primaria",
            "turno": "Mañana",
            "alumnos": 10,
            "secciones": 2,
        },
        {
            "nivel": "secundaria",
            "turno": "Tarde",
            "alumnos": 20,
            "secciones": 3,
        },
    ]


def test_map_state_updates_details_without_emitting_duplicate_points():
    state = SchoolMapState()
    record = _record(longitud=-77.2, latitud=-12.1)
    points = state.add_batch([record])
    school_id = str(points[0]["schoolId"])

    assert state.add_batch([{**record, "nivel": "secundaria"}]) == []
    assert state.details(school_id)["niveles"] == ["primaria", "secundaria"]
    state.clear()
    assert state.details(school_id) is None
    assert state.add_batch([record])[0]["schoolId"] == school_id


def test_invalid_coordinates_do_not_create_map_locations():
    accumulator = SchoolMapAccumulator()

    schools = accumulator.add_batch([_record(longitud=-77.2, latitud=91)])

    assert schools == []


def test_map_locations_include_management_type_and_every_level_glyph():
    accumulator = SchoolMapAccumulator()
    levels = (
        "inicial",
        "primaria",
        "secundaria",
        "basica_alternativa",
        "educacion_especial",
        "superior_pedagogica",
        "superior_artistica",
        "superior_tecnologica",
        "cetpro",
    )

    schools = accumulator.add_batch(
        [
            _record(
                longitud=-77.2,
                latitud=-12.1,
                nivel=level,
                gestion_dependencia="A4" if level == "cetpro" else "A1",
            )
            for level in levels
        ]
    )

    assert schools[0]["gestionTipo"] == "mixta"
    assert schools[0]["nivelGlifos"] == "I · P · S · BA · EE · SP · SA · ST · C"
