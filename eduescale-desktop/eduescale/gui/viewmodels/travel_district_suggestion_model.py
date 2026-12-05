import math
import sys
from collections.abc import Mapping
from functools import cmp_to_key
from typing import Any, ClassVar

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QCollator,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
    Signal,
    Slot,
)


class TravelDistrictSuggestionModel(QAbstractListModel):
    countChanged = Signal()
    selectedCountChanged = Signal()

    _FIELDS = (
        "code",
        "label",
        "selected",
        "straightDistanceSortValue",
        "straightDurationSortValue",
        "roadDistanceSortValue",
        "roadDurationSortValue",
        "straightDistanceText",
        "straightDurationText",
        "roadDistanceText",
        "roadDurationText",
    )
    _FIELD_SET = frozenset(_FIELDS)
    _SORT_FIELDS = frozenset(
        {
            "straightDistanceSortValue",
            "straightDurationSortValue",
            "roadDistanceSortValue",
            "roadDurationSortValue",
        }
    )
    _ROLE_NAMES: ClassVar[dict[int, str]] = {
        int(Qt.ItemDataRole.UserRole) + index + 1: field
        for index, field in enumerate(_FIELDS)
    }
    _ROLE_IDS: ClassVar[dict[str, int]] = {
        field: role for role, field in _ROLE_NAMES.items()
    }

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.setObjectName("travelDistrictSuggestionModel")
        self._rows: list[dict[str, Any]] = []
        self._selected_count = 0
        self._collator = QCollator()

    @Property(int, notify=countChanged)
    def count(self) -> int:
        return len(self._rows)

    @Property(int, notify=selectedCountChanged)
    def selectedCount(self) -> int:
        return self._selected_count

    def roleNames(self) -> dict[int, QByteArray]:
        return {
            role: QByteArray(name.encode("utf-8"))
            for role, name in self._ROLE_NAMES.items()
        }

    def rowCount(
        self, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> int:
        return 0 if parent is not None and parent.isValid() else len(self._rows)

    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ):
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        field = self._ROLE_NAMES.get(int(role))
        return self._rows[index.row()].get(field) if field else None

    @Slot(int, result="QVariantMap")
    def get(self, row: int) -> dict[str, Any]:
        if not 0 <= row < len(self._rows):
            raise IndexError(f"Suggestion row {row} is out of range.")
        return dict(self._rows[row])

    @Slot("QVariantMap")
    def append(self, row: Mapping[str, Any]) -> None:
        fields = set(row)
        if fields != self._FIELD_SET:
            missing = sorted(self._FIELD_SET - fields)
            unexpected = sorted(fields - self._FIELD_SET)
            raise ValueError(
                f"Invalid suggestion row fields; missing={missing}, "
                f"unexpected={unexpected}."
            )
        position = len(self._rows)
        self.beginInsertRows(QModelIndex(), position, position)
        self._rows.append(dict(row))
        selected = bool(row["selected"])
        self._selected_count += int(selected)
        self.endInsertRows()
        self.countChanged.emit()
        if selected:
            self.selectedCountChanged.emit()

    @Slot()
    def clear(self) -> None:
        if not self._rows:
            return
        had_selection = self._selected_count > 0
        self.beginResetModel()
        self._rows.clear()
        self._selected_count = 0
        self.endResetModel()
        self.countChanged.emit()
        if had_selection:
            self.selectedCountChanged.emit()

    @Slot(int, str, "QVariant")
    def setRoleData(self, row: int, field: str, value: Any) -> None:
        if not 0 <= row < len(self._rows):
            raise IndexError(f"Suggestion row {row} is out of range.")
        role = self._ROLE_IDS.get(field)
        if role is None:
            raise ValueError(f"Unknown suggestion role: {field}.")
        if self._rows[row][field] == value:
            return
        selection_delta = (
            int(bool(value)) - int(bool(self._rows[row][field]))
            if field == "selected"
            else 0
        )
        self._rows[row][field] = value
        self._selected_count += selection_delta
        index = self.index(row, 0)
        self.dataChanged.emit(index, index, [role])
        if selection_delta:
            self.selectedCountChanged.emit()

    @Slot(str, bool)
    def sortRows(self, field: str, ascending: bool) -> None:
        if field not in self._SORT_FIELDS:
            raise ValueError(f"Unsupported suggestion sort role: {field}.")

        def compare(left: dict[str, Any], right: dict[str, Any]) -> int:
            left_value = self._sort_value(left[field])
            right_value = self._sort_value(right[field])
            if left_value is None and right_value is not None:
                return 1
            if right_value is None and left_value is not None:
                return -1
            if (
                left_value is not None
                and right_value is not None
                and left_value != right_value
            ):
                result = -1 if left_value < right_value else 1
                return result if ascending else -result
            result = self._collator.compare(str(left["label"]), str(right["label"]))
            return result if ascending else -result

        sorted_rows = sorted(self._rows, key=cmp_to_key(compare))
        if all(current is ordered for current, ordered in zip(self._rows, sorted_rows)):
            return
        self.beginResetModel()
        self._rows = sorted_rows
        self.endResetModel()

    @staticmethod
    def _sort_value(value: Any) -> float | None:
        numeric_value = float(value)
        if (
            not math.isfinite(numeric_value)
            or numeric_value < 0
            or numeric_value >= sys.float_info.max
        ):
            return None
        return numeric_value
