from eduescale.application.schools.catalog import SchoolCatalog


class ListSchools:
    def __init__(self, catalog: SchoolCatalog):
        self._catalog = catalog

    def execute(self, offset: int = 0, limit: int = 100) -> list[dict[str, object]]:
        if offset < 0 or limit <= 0:
            raise ValueError("La posición y el tamaño de página no son válidos.")
        return self._catalog.list_schools(offset, limit)
