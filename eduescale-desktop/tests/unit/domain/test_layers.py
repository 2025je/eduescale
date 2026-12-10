import pytest

from eduescale.domain.layers import (
    DataSource,
    InvalidMoveError,
    LayerEngineSync,
    LayerError,
    LayerManager,
    LockedLayerError,
    SourceInUseError,
)


class FakeEngine:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.fail = False

    def _rec(self, *call) -> None:
        if self.fail:
            raise RuntimeError("motor caído")
        self.calls.append(call)

    def add_source(self, source):
        self._rec("add_source", source.id)

    def update_source(self, source):
        self._rec("update_source", source.id)

    def remove_source(self, source_id):
        self._rec("remove_source", source_id)

    def add_layer(self, layer, renderer, before):
        self._rec("add_layer", layer.id, renderer)

    def remove_layer(self, layer_id, renderer):
        self._rec("remove_layer", layer_id, renderer)

    def set_visibility(self, layer_id, renderer, visible):
        self._rec("visibility", layer_id, renderer, visible)

    def set_opacity(self, layer_id, renderer, opacity):
        self._rec("opacity", layer_id, renderer, opacity)

    def set_style(self, layer, renderer):
        self._rec("style", layer.id, renderer)

    def set_filter(self, layer, renderer):
        self._rec("filter", layer.id, renderer)

    def reorder(self, ordered):
        self._rec("reorder", tuple(ordered))


@pytest.fixture
def manager() -> LayerManager:
    manager = LayerManager()
    manager.sources.register(
        DataSource(id="schools", name="Colegios", location="db://schools")
    )
    return manager


def test_groups_and_layers_create_and_remove(manager):
    group = manager.create_group("Base")
    layer = manager.create_layer("Colegios", source_ids=["schools"], parent_id=group.id)
    assert manager.parent_of(layer.id) is group
    manager.remove_group(group.id)
    assert manager.layers() == []
    assert manager.sources.dependents("schools") == []


def test_remove_group_policy_moves_children(manager):
    group = manager.create_group("G")
    layer = manager.create_layer("L", parent_id=group.id)
    manager.remove_group(group.id, "move_children_to_parent")
    assert manager.parent_of(layer.id) is manager.root


def test_move_and_reorder(manager):
    a = manager.create_layer("A")
    b = manager.create_layer("B")
    group = manager.create_group("G")
    manager.move(a.id, group.id)
    assert manager.parent_of(a.id) is group
    manager.reorder(b.id, 0)
    assert manager.root.children[0] is b
    with pytest.raises(InvalidMoveError):
        manager.move(group.id, group.id)
    inner = manager.create_group("Inner", group.id)
    with pytest.raises(InvalidMoveError):
        manager.move(group.id, inner.id)


def test_shared_source_cannot_be_removed_while_used(manager):
    a = manager.create_layer("A", source_ids=["schools"])
    manager.create_layer("B", source_ids=["schools"])
    with pytest.raises(SourceInUseError):
        manager.sources.remove("schools")
    manager.dissociate_source(a.id, "schools")
    assert manager.sources.get("schools")
    assert len(manager.sources.dependents("schools")) == 1


def test_register_reuses_source_with_same_location(manager):
    same = manager.sources.register(
        DataSource(id="other", name="x", location="db://schools")
    )
    assert same.id == "schools"


def test_source_update_notifies_all_dependents(manager):
    events = []
    manager.sources.subscribe(lambda event, payload: events.append((event, payload)))
    a = manager.create_layer("A", source_ids=["schools"])
    b = manager.create_layer("B", source_ids=["schools"])
    manager.sources.update("schools", feature_count=10)
    event, payload = events[-1]
    assert event == "source_updated"
    assert set(payload["layer_ids"]) == {a.id, b.id}
    assert manager.sources.get("schools").version == 1


def test_effective_visibility_considers_ancestors(manager):
    outer = manager.create_group("Outer")
    inner = manager.create_group("Inner", outer.id)
    layer = manager.create_layer("L", parent_id=inner.id)
    assert manager.effective_visibility(layer.id)
    manager.set_visible(outer.id, False)
    assert not manager.effective_visibility(layer.id)
    assert layer.visible


def test_independent_filters_and_duplicate_shares_source(manager):
    a = manager.create_layer("A", source_ids=["schools"])
    manager.set_filters(a.id, [{"property": "gestion", "op": "==", "value": "publica"}])
    copy_ = manager.duplicate_layer(a.id)
    manager.set_filters(copy_.id, [])
    assert a.filters and not copy_.filters
    assert copy_.source_ids == ["schools"]
    assert len(manager.sources.all()) == 1
    assert set(manager.sources.dependents("schools")) == {a.id, copy_.id}


def test_locked_layer_rejects_changes(manager):
    layer = manager.create_layer("A")
    manager.set_locked(layer.id, True)
    with pytest.raises(LockedLayerError):
        manager.set_opacity(layer.id, 0.5)
    with pytest.raises(LockedLayerError):
        manager.remove_layer(layer.id)


def test_persistence_roundtrip(manager):
    group = manager.create_group("G")
    layer = manager.create_layer("A", source_ids=["schools"], parent_id=group.id)
    manager.set_style(layer.id, "color", "#112233")
    manager.set_visible(group.id, False)
    manager.select(layer.id)
    data = manager.to_dict()
    assert "features" not in str(data)

    restored = LayerManager()
    restored.load(data)
    assert restored.to_dict() == data
    assert restored.sources.dependents("schools") == [layer.id]
    with pytest.raises(LayerError):
        restored.load({"schema": 99})


def test_engine_sync_and_errors(manager):
    engine = FakeEngine()
    errors = []
    LayerEngineSync(manager, engine, lambda op, err: errors.append(op))
    layer = manager.create_layer("A", source_ids=["schools"])
    manager.sources.update("schools")
    assert ("add_source", "schools") in engine.calls
    assert ("add_layer", layer.id, "marker") in engine.calls
    manager.sources.update("schools")
    assert ("update_source", "schools") in engine.calls

    group = manager.create_group("G")
    manager.move(layer.id, group.id)
    manager.set_visible(group.id, False)
    assert ("visibility", layer.id, "marker", False) in engine.calls

    engine.fail = True
    manager.set_opacity(layer.id, 0.3)
    assert errors == ["set_opacity"]


def test_rebuild_after_style_reload(manager):
    engine = FakeEngine()
    sync = LayerEngineSync(manager, engine)
    layer = manager.create_layer("A", source_ids=["schools"])
    manager.sources.update("schools")
    engine.calls.clear()
    sync.rebuild()
    assert ("add_source", "schools") in engine.calls
    assert ("add_layer", layer.id, "marker") in engine.calls
