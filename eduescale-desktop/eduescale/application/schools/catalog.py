from typing import Protocol


class SchoolCatalog(Protocol):
    def school_details(self, school_id: str) -> dict[str, object] | None: ...

    def list_schools(self, offset: int, limit: int) -> list[dict[str, object]]: ...
