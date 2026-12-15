import hashlib
import json


class SchoolDataQuality:
    def __init__(self, *, check_duplicates: bool) -> None:
        self._check_duplicates = check_duplicates
        self._records: set[bytes] = set()
        self._unlocated: set[str] = set()
        self.duplicate_records = 0

    def add_records(self, records: list[dict[str, object]]) -> None:
        if not self._check_duplicates:
            return
        for record in records:
            encoded = json.dumps(
                record, sort_keys=True, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            digest = hashlib.sha256(encoded).digest()
            if digest in self._records:
                self.duplicate_records += 1
            else:
                self._records.add(digest)

    def update_schools(self, schools: list[dict[str, object]]) -> None:
        for school in schools:
            school_id = str(school["schoolId"])
            if school["longitud"] is None or school["latitud"] is None:
                self._unlocated.add(school_id)
            else:
                self._unlocated.discard(school_id)

    def finish(self) -> None:
        self._records.clear()

    @property
    def unlocated_schools(self) -> int:
        return len(self._unlocated)
