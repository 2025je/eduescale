from eduescale.application.schools.catalog import SchoolCatalog


class GetSchoolDetails:
    def __init__(self, catalog: SchoolCatalog):
        self._catalog = catalog

    def execute(self, school_id: str) -> dict[str, object] | None:
        if not school_id:
            raise ValueError("El identificador del colegio no puede estar vacío.")
        return self._catalog.school_details(school_id)
