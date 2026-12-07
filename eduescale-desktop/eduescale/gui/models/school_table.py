from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Slot

LEVEL_LABELS = {
    "inicial": "Inicial",
    "primaria": "Primaria",
    "secundaria": "Secundaria",
    "basica_alternativa": "Básica Alternativa",
    "educacion_especial": "Educación Especial",
    "superior_pedagogica": "Superior Pedagógica",
    "superior_artistica": "Superior Artística",
    "superior_tecnologica": "Superior Tecnológica",
    "cetpro": "CETPRO",
}
MANAGEMENT_LABELS = {"publica": "Pública", "privada": "Privada"}
_NO_PARENT = QModelIndex()

COLUMNS = (
    ("Ubicación", 110),
    ("Código local", 110),
    ("Colegio", 280),
    ("Nivel", 200),
    ("Gestión", 90),
    ("Alumnos", 80),
    ("Secciones", 80),
    ("Departamento", 130),
    ("Provincia", 130),
    ("Distrito", 130),
    ("Dirección", 260),
)


def _count(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return ""
    return f"{value:,.0f}"


def _row(details: dict[str, object]) -> list[str]:
    levels = details.get("niveles")
    gestion = str(details.get("gestion") or "")
    located = all(
        isinstance(details.get(key), (int, float)) for key in ("latitud", "longitud")
    )
    return [
        "Ver en mapa" if located else "Sin ubicación",
        str(details.get("codigoLocal") or ""),
        str(details.get("nombre") or ""),
        ", ".join(
            LEVEL_LABELS.get(str(level), str(level))
            for level in (levels if isinstance(levels, list) else [])
        ),
        MANAGEMENT_LABELS.get(gestion, "No informada"),
        _count(details.get("alumnos")),
        _count(details.get("secciones")),
        str(details.get("departamento") or ""),
        str(details.get("provincia") or ""),
        str(details.get("distrito") or ""),
        str(details.get("direccion") or ""),
    ]


class SchoolTableModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list[list[str]] = []
        self._ids: list[str] = []
        self._positions: dict[str, int] = {}

    def rowCount(self, parent=_NO_PARENT):
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=_NO_PARENT):
        return 0 if parent.isValid() else len(COLUMNS)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role != Qt.ItemDataRole.DisplayRole:
            return None
        return self._rows[index.row()][index.column()]

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if (
            role == Qt.ItemDataRole.DisplayRole
            and orientation == Qt.Orientation.Horizontal
            and 0 <= section < len(COLUMNS)
        ):
            return COLUMNS[section][0]
        return None

    @Slot(int, result=int)
    def columnWidth(self, column: int) -> int:
        return COLUMNS[column][1] if 0 <= column < len(COLUMNS) else 100

    @Slot(int, result=str)
    def schoolIdAt(self, row: int) -> str:
        return self._ids[row] if 0 <= row < len(self._ids) else ""

    def clear(self) -> None:
        self.beginResetModel()
        self._rows.clear()
        self._ids.clear()
        self._positions.clear()
        self.endResetModel()

    def upsert(self, schools: list[dict[str, object]]) -> None:
        new_ids: list[str] = []
        for details in schools:
            school_id = str(details["schoolId"])
            position = self._positions.get(school_id)
            if position is None:
                if school_id not in new_ids:
                    new_ids.append(school_id)
                continue
            self._rows[position] = _row(details)
            self.dataChanged.emit(
                self.index(position, 0), self.index(position, len(COLUMNS) - 1)
            )
        pending = {
            str(d["schoolId"]): d for d in schools if str(d["schoolId"]) in new_ids
        }
        if not new_ids:
            return
        first = len(self._rows)
        self.beginInsertRows(QModelIndex(), first, first + len(new_ids) - 1)
        for school_id in new_ids:
            self._positions[school_id] = len(self._rows)
            self._ids.append(school_id)
            self._rows.append(_row(pending[school_id]))
        self.endInsertRows()
