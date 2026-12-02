import sys

from PySide6.QtCore import QAbstractListModel

from eduescale.gui.viewmodels.travel_district_suggestion_model import (
    TravelDistrictSuggestionModel,
)


def _row(code: str, label: str, distance: float) -> dict[str, object]:
    return {
        "code": code,
        "label": label,
        "selected": True,
        "straightDistanceSortValue": distance,
        "straightDurationSortValue": sys.float_info.max,
        "roadDistanceSortValue": sys.float_info.max,
        "roadDurationSortValue": sys.float_info.max,
        "straightDistanceText": "—",
        "straightDurationText": "—",
        "roadDistanceText": "—",
        "roadDurationText": "—",
    }


def _codes(model: TravelDistrictSuggestionModel) -> list[str]:
    role_ids = {bytes(name).decode(): role for role, name in model.roleNames().items()}
    return [
        model.data(model.index(row, 0), role_ids["code"]) for row in range(model.count)
    ]


def test_suggestion_model_exposes_roles_and_notifies_data_changes():
    model = TravelDistrictSuggestionModel()
    assert isinstance(model, QAbstractListModel)

    model.append(_row("150101", "Lima", 2.5))
    assert model.count == 1
    assert model.rowCount() == 1
    assert model.get(0)["label"] == "Lima"

    selected_role = next(
        role for role, name in model.roleNames().items() if bytes(name) == b"selected"
    )
    index = model.index(0, 0)
    changes = []
    model.dataChanged.connect(
        lambda first, last, roles: changes.append((first.row(), last.row(), roles))
    )
    model.setRoleData(0, "selected", False)

    assert model.data(index, selected_role) is False
    assert changes == [(0, 0, [selected_role])]

    model.clear()
    assert model.count == 0
    assert model.rowCount() == 0


def test_suggestion_model_sorts_metrics_and_keeps_missing_values_last():
    model = TravelDistrictSuggestionModel()
    model.append(_row("far", "Lejos", 10.0))
    model.append(_row("near", "Cerca", 2.0))
    model.append(_row("missing", "Sin métrica", sys.float_info.max))

    model.sortRows("straightDistanceSortValue", True)
    assert _codes(model) == ["near", "far", "missing"]

    model.sortRows("straightDistanceSortValue", False)
    assert _codes(model) == ["far", "near", "missing"]
