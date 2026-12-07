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


def test_suggestion_model_exposes_roles_and_notifies_data_changes(qtbot):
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
    with qtbot.waitSignal(model.dataChanged, timeout=5000) as changed:
        model.setRoleData(0, "selected", False)

    assert model.data(index, selected_role) is False
    assert changes == [(0, 0, [selected_role])]
    assert changed.args[0].row() == changed.args[1].row() == 0
    assert changed.args[2] == [selected_role]

    model.clear()
    assert model.count == 0
    assert model.rowCount() == 0


def test_suggestion_model_sorts_metrics_and_keeps_missing_values_last(qtbot):
    model = TravelDistrictSuggestionModel()
    model.append(_row("far", "Lejos", 10.0))
    model.append(_row("near", "Cerca", 2.0))
    model.append(_row("missing", "Sin métrica", sys.float_info.max))

    with qtbot.waitSignal(model.modelReset, timeout=5000):
        model.sortRows("straightDistanceSortValue", True)
    assert _codes(model) == ["near", "far", "missing"]

    with qtbot.waitSignal(model.modelReset, timeout=5000):
        model.sortRows("straightDistanceSortValue", False)
    assert _codes(model) == ["far", "near", "missing"]


def test_selected_count_tracks_insert_selection_and_clear(qtbot):
    model = TravelDistrictSuggestionModel()
    with qtbot.waitSignal(model.selectedCountChanged, timeout=5000):
        model.append(_row("one", "Uno", 1.0))
    assert model.selectedCount == 1
    with qtbot.assertNotEmitted(model.selectedCountChanged):
        model.append({**_row("two", "Dos", 2.0), "selected": False})
        model.setRoleData(0, "straightDistanceText", "1 km")
    assert model.selectedCount == 1
    with qtbot.waitSignal(model.selectedCountChanged, timeout=5000):
        model.setRoleData(1, "selected", True)
    assert model.selectedCount == 2
    with qtbot.waitSignal(model.selectedCountChanged, timeout=5000):
        model.setRoleData(0, "selected", False)
    assert model.selectedCount == 1
    with qtbot.waitSignal(model.selectedCountChanged, timeout=5000):
        model.clear()
    assert model.selectedCount == 0
