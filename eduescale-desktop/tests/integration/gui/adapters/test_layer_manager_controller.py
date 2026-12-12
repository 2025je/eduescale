import json

from PySide6.QtCore import QCoreApplication, QModelIndex, QSettings, Qt, Signal

from eduescale.gui.adapters.layer_manager import (
    LayerManagerController,
    schools_limit_message,
)
from eduescale.gui.services.preferences import QSettingsDesktopPreferences


def _controller(tmp_path):
    QCoreApplication.instance() or QCoreApplication([])
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    preferences = QSettingsDesktopPreferences(settings)
    return LayerManagerController(preferences), preferences


def _roles(model):
    return {bytes(name).decode(): role for role, name in model.roleNames().items()}


def _names(model, parent=None):
    parent = QModelIndex() if parent is None else parent
    return [
        model.data(model.index(row, 0, parent), Qt.ItemDataRole.DisplayRole)
        for row in range(model.rowCount(parent))
    ]


def test_default_tree_is_hierarchical_with_builtin_layers(tmp_path):
    controller, _ = _controller(tmp_path)
    model = controller.model
    assert _names(model) == ["Colegios y visitas", "Viaje", "Territorio", "Mapa"]
    visits_group = model.index(0, 0)
    assert _names(model, visits_group) == [
        "Visitas",
        "Colegios",
        "Mapa de calor de colegios",
    ]
    assert model.parent(model.index(0, 0, visits_group)) == visits_group


def test_saved_views_restore_layer_visibility_and_camera(tmp_path):
    controller, _ = _controller(tmp_path)
    schools = next(
        layer
        for layer in controller._manager.layers()
        if layer.metadata.get("builtin") == "schools"
    )
    camera = {"longitude": -77.0, "latitude": -12.0, "zoom": 9.0}
    controller.saveView("Lima", json.dumps(camera))
    assert controller.savedViews == ["Lima"]

    controller.setVisible(schools.id, False)
    assert not controller._manager.layer(schools.id).visible
    assert json.loads(controller.applyView("Lima")) == camera
    assert controller._manager.layer(schools.id).visible

    controller.deleteView("Lima")
    assert controller.savedViews == []
    assert controller.applyView("Lima") == ""


def test_model_emits_row_signals_for_insert_remove_and_move(tmp_path):
    controller, _ = _controller(tmp_path)
    model = controller.model
    events = []
    model.rowsInserted.connect(lambda *_: events.append("insert"))
    model.rowsAboutToBeRemoved.connect(lambda *_: events.append("remove"))
    model.rowsMoved.connect(lambda *_: events.append("move"))

    controller.createGroup("Mis capas", "")
    assert _names(model)[-1] == "Mis capas"
    group_id = model.data(model.index(4, 0), _roles(model)["nodeId"])

    controller.move(group_id, "", 0)
    assert _names(model)[0] == "Mis capas"
    controller.remove(group_id, "delete_children")
    assert "Mis capas" not in _names(model)
    assert events == ["insert", "move", "remove"]


def test_builtin_layers_cannot_be_removed_and_errors_are_reported(tmp_path):
    controller, _ = _controller(tmp_path)
    errors = []
    controller.errorOccurred.connect(errors.append)
    model = controller.model
    layer_id = model.data(model.index(0, 0, model.index(2, 0)), _roles(model)["nodeId"])
    controller.remove(layer_id, "delete_children")
    assert errors and _names(model, model.index(2, 0)) == [
        "Distritos seleccionados",
        "Distritos",
        "Áreas alcanzables",
    ]


def test_derived_layer_shares_source_and_group_hides_effective_visibility(tmp_path):
    controller, _ = _controller(tmp_path)
    model = controller.model
    roles = _roles(model)
    controller.createLayer("Colegios filtrados", "point", "schools", "")
    layer = controller.active
    assert layer["sources"][0]["id"] == "schools"
    assert (
        next(s for s in controller.sources if s["id"] == "schools")["layers"].count(
            "Colegios filtrados"
        )
        == 1
    )

    controller.setStyle(layer["id"], "color", "#112233")
    controller.setFilters(
        layer["id"],
        json.dumps([{"property": "gestionTipo", "op": "==", "value": "publica"}]),
    )
    assert controller.active["style"]["color"] == "#112233"
    names = [field["name"] for field in controller.active["filterFields"]]
    assert names == ["gestionTipo", "nivelGlifos", "nombre", "visitStatus"]
    group = model.index(0, 0)
    controller.setVisible(model.data(group, roles["nodeId"]), False)
    child = model.index(0, 0, group)
    assert model.data(child, roles["nodeEffectiveVisible"]) is False


def test_set_filters_rejects_entries_that_are_not_objects(tmp_path):
    controller, _ = _controller(tmp_path)
    controller.createLayer("Colegios filtrados", "point", "schools", "")
    layer_id = controller.active["id"]

    controller.setFilters(layer_id, json.dumps(["gestionTipo", 3]))

    assert controller.active["filters"] == []


def test_reach_visibility_tracks_layer_group_and_opacity(tmp_path):
    controller, _ = _controller(tmp_path)
    reach = next(
        layer
        for layer in controller._manager.layers()
        if layer.metadata.get("builtin") == "reach"
    )
    group = controller._manager.parent_of(reach.id)
    assert controller.reachVisible
    controller.setVisible(group.id, False)
    assert not controller.reachVisible
    controller.setVisible(group.id, True)
    controller.setVisible(reach.id, False)
    assert not controller.reachVisible
    controller.setVisible(reach.id, True)
    controller.setOpacity(reach.id, 0)
    assert not controller.reachVisible
    controller.setOpacity(reach.id, 1)
    assert controller.reachVisible


def test_builtin_schools_layer_keeps_filter_fields_without_sources(tmp_path):
    controller, _ = _controller(tmp_path)
    model = controller.model
    schools_id = model.data(
        model.index(1, 0, model.index(0, 0)), _roles(model)["nodeId"]
    )
    controller.select(schools_id)
    controller.dissociateSource(schools_id, "schools")
    assert controller.active["sources"] == []
    assert controller.active["filterFields"]


def test_scripts_are_sent_only_after_map_is_ready_and_use_layer_ops(tmp_path):
    controller, _ = _controller(tmp_path)
    scripts = []
    controller.scriptReady.connect(scripts.append)
    controller.createLayer("Extra", "point", "schools", "")
    assert scripts == []

    controller.setMapReady(True)
    assert scripts and all(s.startswith("window.applyLayerOps(") for s in scripts)
    assert any("school-points" in s for s in scripts)
    scripts.clear()
    controller.setOpacity(controller.active["id"], 0.4)
    assert any('"circle-opacity"' in s and "0.4" in s for s in scripts)


def test_tree_is_persisted_and_restored(tmp_path):
    controller, preferences = _controller(tmp_path)
    controller.createLayer("Persistente", "point", "schools", "")
    controller.save()

    restored = LayerManagerController(preferences)
    names = [
        node
        for row in range(restored.model.rowCount())
        for node in _names(restored.model, restored.model.index(row, 0))
    ]
    assert "Persistente" not in names  # está en la raíz, no dentro de un grupo
    assert "Persistente" in _names(restored.model)
    assert any(s["id"] == "schools" for s in restored.sources)


def test_saved_builtin_renderers_are_aligned_so_reorder_does_not_fail(tmp_path):
    controller, preferences = _controller(tmp_path)
    state = controller._manager.to_dict()

    def stale(nodes):
        for node in nodes:
            if node.get("metadata", {}).get("builtin") == "districts":
                node["renderers"] = ["fill", "outline"]
            stale(node.get("children", []))

    stale(state["tree"])
    preferences.save_ui_state("layerTree", json.dumps(state))

    restored = LayerManagerController(preferences)
    errors = []
    restored.errorOccurred.connect(errors.append)
    restored.moveWithinParent(restored._manager.layers()[0].id, 1)
    assert errors == []


def test_roads_layer_is_hidden_by_default_and_toggles_layout_visibility(tmp_path):
    controller, preferences = _controller(tmp_path)
    group = controller.model.index(1, 0)
    assert _names(controller.model, group)[1:] == ["Rutas", "Carreteras", "Medición"]
    roads = next(
        layer
        for layer in controller._manager.layers()
        if layer.metadata.get("builtin") == "roads"
    )
    assert roads.visible is False

    scripts = []
    controller.scriptReady.connect(scripts.append)
    controller.setMapReady(True)
    scripts.clear()
    controller.setVisible(roads.id, True)
    assert any(
        '"layout"' in s and '"road-major"' in s and "visible" in s for s in scripts
    )

    controller.save()
    restored = LayerManagerController(preferences)
    assert any(
        layer.metadata.get("builtin") == "roads" for layer in restored._manager.layers()
    )


def test_roads_source_follows_road_network_availability(tmp_path):
    from PySide6.QtCore import QObject

    class Graph(QObject):
        stateChanged = Signal()
        available = False

    controller, _ = _controller(tmp_path)
    graph = Graph()
    controller.track_road_network(graph)
    source = next(s for s in controller.sources if s["id"] == "roads")
    assert source["state"] == "error"

    graph.available = True
    graph.stateChanged.emit()
    source = next(s for s in controller.sources if s["id"] == "roads")
    assert source["state"] == "ready"


def test_corrupt_saved_tree_falls_back_to_defaults(tmp_path):
    _, preferences = _controller(tmp_path)
    preferences.save_ui_state("layerTree", json.dumps({"schema": 99, "tree": []}))
    restored = LayerManagerController(preferences)
    assert _names(restored.model)[0] == "Colegios y visitas"


def test_school_limit_is_source_state_not_user_visibility(tmp_path):
    controller, _ = _controller(tmp_path)
    controller.setSchoolsLimited(True, schools_limit_message(10_000))
    source = next(s for s in controller.sources if s["id"] == "schools")
    assert source["state"] == "limited"
    assert "10 000" in source["error"]
    assert controller.schoolsVisible

    model = controller.model
    group = model.index(0, 0)
    state_role = _roles(model)["nodeState"]
    assert model.data(model.index(1, 0, group), state_role) == "limited"

    controller.setSchoolsLimited(False, "")
    source = next(s for s in controller.sources if s["id"] == "schools")
    assert source["state"] == "ready"
    assert source["error"] == ""


def test_undo_redo_restore_structure_and_coalesce_style_changes(tmp_path):
    controller, _ = _controller(tmp_path)
    model = controller.model
    assert not controller.canUndo
    controller.createGroup("Mis capas", "")
    assert _names(model)[-1] == "Mis capas" and controller.canUndo
    controller.undo()
    assert "Mis capas" not in _names(model)
    assert controller.canRedo and not controller.canUndo
    controller.redo()
    assert _names(model)[-1] == "Mis capas"

    layer_id = model.data(model.index(0, 0, model.index(0, 0)), _roles(model)["nodeId"])
    for opacity in (0.8, 0.6, 0.4):
        controller.setOpacity(layer_id, opacity)
    controller.undo()
    assert controller._manager.layer(layer_id).opacity == 1.0
    controller.undo()
    assert "Mis capas" not in _names(model)


def test_reset_layout_restores_default_positions_and_is_undoable(tmp_path):
    controller, _ = _controller(tmp_path)
    model = controller.model
    controller.createGroup("Mis capas", "")
    custom_id = model.data(model.index(4, 0), _roles(model)["nodeId"])
    controller.move(custom_id, "", 0)
    visits_group = model.index(1, 0)
    first = model.data(model.index(0, 0, visits_group), _roles(model)["nodeId"])
    controller.moveInto(first, custom_id)
    controller.resetLayout()
    assert _names(model) == [
        "Colegios y visitas",
        "Viaje",
        "Territorio",
        "Mapa",
        "Mis capas",
    ]
    assert _names(model, model.index(0, 0)) == [
        "Visitas",
        "Colegios",
        "Mapa de calor de colegios",
    ]
    controller.undo()
    assert _names(model)[0] == "Mis capas"


def test_history_lists_steps_and_jumps_to_any_of_them(tmp_path):
    controller, _ = _controller(tmp_path)
    model = controller.model
    controller.createGroup("A", "")
    controller.createGroup("B", "")
    assert [s["label"] for s in controller.history] == [
        "Crear grupo «A»",
        "Crear grupo «B»",
    ]
    controller.goToHistory(0)
    assert _names(model)[-1] == "Mapa"
    assert [s["done"] for s in controller.history] == [False, False]
    assert controller.redoLabel == "Crear grupo «A»"
    controller.goToHistory(2)
    assert _names(model)[-2:] == ["A", "B"]
