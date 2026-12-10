"""Controlador QML del administrador de capas.

QML nunca toca las entidades del dominio: solo invoca estos slots y lee el
modelo de árbol y los mapas de propiedades de la capa activa.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from functools import partial
from typing import Any

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from eduescale.domain.layers import (
    Layer,
    LayerEngineSync,
    LayerError,
    LayerGroup,
    LayerManager,
)
from eduescale.gui.adapters.layer_tree_model import LayerTreeModel
from eduescale.gui.adapters.maplibre_layers import (
    BUILTIN_LAYERS,
    DERIVABLE_SOURCES,
    SOURCE_FIELDS,
    MapLibreEngine,
    add_missing_builtin_layers,
    is_builtin,
    register_builtin_sources,
    seed_default_layers,
)
from eduescale.gui.services.preferences import DesktopPreferencesPort

LOGGER = logging.getLogger(__name__)
_DERIVED_RENDERERS = {
    "point": ["marker"],
    "line": ["line"],
    "polygon": ["fill", "outline"],
}


def schools_limit_message(limit: int) -> str:
    return (
        f"Hay más de {limit:,} colegios en esta vista; acerque el mapa para mostrarlos."
    ).replace(",", " ")


class LayerManagerController(QObject):
    activeChanged = Signal()
    sourcesChanged = Signal()
    scriptReady = Signal(str)
    schoolsVisibleChanged = Signal()
    errorOccurred = Signal(str)

    def __init__(
        self, preferences: DesktopPreferencesPort, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._preferences = preferences
        self._manager = LayerManager()
        self._model = LayerTreeModel(self._manager, self)
        self._map_ready = False
        self._schools_visible = True
        self._engine = MapLibreEngine(self._manager, self._emit_ops)
        self._sync = LayerEngineSync(self._manager, self._engine, self._engine_error)
        self._restore()
        self._schools_visible = self._read_schools_visible()
        self._manager.subscribe(self._on_event)
        self._manager.sources.subscribe(self._on_event)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(300)
        self._save_timer.timeout.connect(self.save)

    # -- propiedades ------------------------------------------------------

    @Property(QObject, constant=True)  # type: ignore[arg-type]
    def model(self) -> QObject:
        return self._model

    @Property(bool, notify=schoolsVisibleChanged)  # type: ignore[arg-type]
    def schoolsVisible(self) -> bool:
        return self._schools_visible

    @Property("QVariantMap", notify=activeChanged)  # type: ignore[arg-type]
    def active(self) -> dict[str, Any]:
        node_id = self._manager.active_id
        if node_id is None:
            return {}
        node = self._manager.find(node_id)
        if isinstance(node, LayerGroup):
            return {
                "id": node.id,
                "kind": "group",
                "name": node.name,
                "visible": node.visible,
            }
        return self._layer_map(node)

    @Property("QVariantList", notify=sourcesChanged)  # type: ignore[arg-type]
    def sources(self) -> list[dict[str, Any]]:
        users = self._manager.sources.dependents
        return [
            {
                "id": s.id,
                "name": s.name,
                "type": s.type,
                "format": s.format,
                "state": s.state,
                "error": s.error or "",
                "featureCount": -1 if s.feature_count is None else s.feature_count,
                "updatedAt": s.updated_at or "",
                "layers": [self._manager.layer(i).name for i in users(s.id)],
                "derivable": s.metadata.get("maplibre") in DERIVABLE_SOURCES,
                "geometry": s.metadata.get("geometry", ""),
            }
            for s in self._manager.sources.all()
        ]

    # -- mapa -------------------------------------------------------------

    @Slot(bool)
    def setMapReady(self, ready: bool) -> None:
        """Al estar listo (o recargar) el mapa se reenvía el estado lógico completo."""
        self._map_ready = bool(ready)
        if self._map_ready:
            self._sync.rebuild()

    @Slot(str, int)
    def sourceLoaded(self, source_id: str, feature_count: int) -> None:
        try:
            self._manager.sources.update(
                source_id,
                feature_count=feature_count,
                updated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )
        except LayerError as error:
            self._fail(error)

    # -- casos de uso -----------------------------------------------------

    @Slot(str, str)
    def createGroup(self, name: str, parent_id: str = "") -> None:
        self._run(lambda: self._model.create_group(name, self._parent_for(parent_id)))

    @Slot(str, str, str, str)
    def createLayer(
        self, name: str, geometry: str, source_id: str, parent_id: str = ""
    ) -> None:
        def create() -> None:
            if geometry not in _DERIVED_RENDERERS:
                raise LayerError(f"Geometría no soportada: {geometry}")
            source = self._manager.sources.get(source_id)
            if source.metadata.get("maplibre") not in DERIVABLE_SOURCES:
                raise LayerError("Esta fuente no admite capas adicionales")
            layer = self._model.create_layer(
                self._parent_for(parent_id),
                lambda parent, index: self._manager.create_layer(
                    name,
                    geometry,
                    [source_id],
                    parent_id=parent,
                    index=index,
                    renderers=_DERIVED_RENDERERS[geometry],
                ),
            )
            self._manager.select(layer.id)

        self._run(create)

    @Slot(str)
    def duplicate(self, layer_id: str) -> None:
        def duplicate() -> None:
            layer = self._manager.layer(layer_id)
            if is_builtin(layer):
                raise LayerError("Las capas integradas no se duplican")
            self._model.reset(lambda: self._manager.duplicate_layer(layer_id))

        self._run(duplicate)

    @Slot(str, str)
    def remove(self, node_id: str, policy: str = "delete_children") -> None:
        def remove() -> None:
            node = self._manager.find(node_id)
            builtins = [
                n
                for n in (
                    [node] if isinstance(node, Layer) else self._manager.walk(node)
                )  # type: ignore[arg-type]
                if isinstance(n, Layer) and is_builtin(n)
            ]
            if builtins and not (
                isinstance(node, LayerGroup) and policy == "move_children_to_parent"
            ):
                raise LayerError(
                    "Las capas integradas no se eliminan; puede ocultarlas"
                )
            self._model.remove_node(node_id, policy)

        self._run(remove)

    @Slot(str, str)
    def rename(self, node_id: str, name: str) -> None:
        self._run(lambda: self._manager.rename(node_id, name))

    @Slot(str, bool)
    def setVisible(self, node_id: str, visible: bool) -> None:
        self._run(lambda: self._manager.set_visible(node_id, visible))

    @Slot(str, bool)
    def setExpanded(self, group_id: str, expanded: bool) -> None:
        self._run(lambda: self._manager.set_expanded(group_id, expanded))

    @Slot(str, float)
    def setOpacity(self, layer_id: str, opacity: float) -> None:
        self._run(lambda: self._manager.set_opacity(layer_id, opacity))

    @Slot(str, bool)
    def setLocked(self, layer_id: str, locked: bool) -> None:
        self._run(lambda: self._manager.set_locked(layer_id, locked))

    @Slot(str, str, "QVariant")
    def setStyle(self, layer_id: str, key: str, value: Any) -> None:
        self._run(lambda: self._manager.set_style(layer_id, key, value))

    @Slot(str, str)
    def setFilters(self, layer_id: str, filters_json: str) -> None:
        def apply() -> None:
            try:
                filters = json.loads(filters_json or "[]")
            except ValueError as error:
                raise LayerError("Los filtros no son JSON válido") from error
            if not isinstance(filters, list):
                raise LayerError("Los filtros deben ser una lista")
            self._manager.set_filters(layer_id, filters)

        self._run(apply)

    @Slot(str, bool)
    def setLabels(self, layer_id: str, enabled: bool) -> None:
        self._run(
            lambda: self._manager.set_labels(
                layer_id, {"enabled": enabled, "field": "nombre"}
            )
        )

    @Slot(str, str, int)
    def move(self, node_id: str, parent_id: str, row: int) -> None:
        def move() -> None:
            if not self._model.move_node(node_id, self._parent_for(parent_id), row):
                raise LayerError("Movimiento no permitido")

        self._run(move)

    @Slot(str, str)
    def moveBefore(self, node_id: str, target_id: str) -> None:
        def move() -> None:
            parent = self._manager.parent_of(target_id)
            row = parent.children.index(self._manager.find(target_id))
            self._model.move_node(node_id, parent.id, row)

        self._run(move)

    @Slot(str, str)
    def moveInto(self, node_id: str, group_id: str) -> None:
        self._run(
            lambda: self._model.move_node(
                node_id, group_id, len(self._manager.group(group_id).children)
            )
        )

    @Slot(str, int)
    def moveWithinParent(self, node_id: str, offset: int) -> None:
        """Sube (-1) o baja (+1) un elemento dentro de su grupo."""
        parent = self._manager.parent_of(node_id)
        row = parent.children.index(self._manager.find(node_id))
        target = row + offset + (1 if offset > 0 else 0)
        self._run(lambda: self._model.move_node(node_id, parent.id, target))

    @Slot(str)
    def select(self, node_id: str) -> None:
        self._run(lambda: self._manager.select(node_id or None))

    @Slot(str)
    def selectBuiltin(self, key: str) -> None:
        for layer in self._manager.layers():
            if layer.metadata.get("builtin") == key:
                self._run(partial(self._manager.select, layer.id))
                return

    @Slot(str, str)
    def associateSource(self, layer_id: str, source_id: str) -> None:
        self._run(lambda: self._manager.associate_source(layer_id, source_id))

    @Slot(str, str)
    def dissociateSource(self, layer_id: str, source_id: str) -> None:
        self._run(lambda: self._manager.dissociate_source(layer_id, source_id))

    @Slot(str)
    def removeSource(self, source_id: str) -> None:
        self._run(lambda: self._manager.sources.remove(source_id))

    @Slot()
    def save(self) -> None:
        state = json.dumps(self._manager.to_dict())
        if not self._preferences.save_ui_state("layerTree", state):
            LOGGER.error("No se pudo guardar el árbol de capas.")

    # -- internos ---------------------------------------------------------

    def _parent_for(self, parent_id: str) -> str:
        if parent_id:
            try:
                self._manager.group(parent_id)
                return parent_id
            except LayerError:
                pass
        return self._manager.root.id

    def _run(self, action: Any) -> None:
        try:
            action()
        except LayerError as error:
            self._fail(error)

    def _fail(self, error: Exception) -> None:
        LOGGER.warning("Capas: %s", error)
        self.errorOccurred.emit(str(error))

    def _engine_error(self, operation: str, error: Exception) -> None:
        LOGGER.error("Motor cartográfico (%s): %s", operation, error)
        self.errorOccurred.emit(f"No se pudo aplicar la capa en el mapa ({operation}).")

    def _emit_ops(self, ops: list[dict[str, Any]]) -> None:
        if self._map_ready:
            self.scriptReady.emit(f"window.applyLayerOps({json.dumps(ops)});")

    def _schools_layer(self) -> Layer | None:
        return next(
            (
                layer
                for layer in self._manager.layers()
                if layer.metadata.get("builtin") == "schools"
            ),
            None,
        )

    @Slot(bool, str)
    def setSchoolsLimited(self, exceeded: bool, message: str) -> None:
        """Marca el límite de colegios visibles sin tocar la visibilidad elegida."""
        try:
            if exceeded:
                self._manager.sources.mark_limited("schools", message)
            else:
                self._manager.sources.clear_limit("schools")
        except LayerError as error:
            self._fail(error)

    @Slot(bool)
    def setSchoolsVisible(self, visible: bool) -> None:
        layer = self._schools_layer()
        if layer is not None:
            self.setVisible(layer.id, visible)

    def _read_schools_visible(self) -> bool:
        layer = self._schools_layer()
        return layer is None or self._manager.effective_visibility(layer.id)

    def _on_event(self, event: str, payload: dict[str, Any]) -> None:
        if event in {"visibility_changed", "structure_changed"}:
            visible = self._read_schools_visible()
            if visible != self._schools_visible:
                self._schools_visible = visible
                self.schoolsVisibleChanged.emit()
        if event in {
            "selection_changed",
            "node_changed",
            "style_changed",
            "opacity_changed",
            "filter_changed",
            "sources_changed",
            "visibility_changed",
            "structure_changed",
        }:
            self.activeChanged.emit()
        if event.startswith("source") or event in {
            "sources_changed",
            "layer_added",
            "layer_removed",
        }:
            self.sourcesChanged.emit()
        if event != "selection_changed":
            self._save_timer.start()

    def _filter_fields(self, layer: Layer) -> list[dict[str, Any]]:
        source_ids = list(layer.source_ids)
        if is_builtin(layer):
            source_ids.append(BUILTIN_LAYERS[layer.metadata["builtin"]]["source"])
        for source_id in source_ids:
            maplibre_id = self._manager.sources.get(source_id).metadata.get("maplibre")
            if maplibre_id in SOURCE_FIELDS:
                return SOURCE_FIELDS[maplibre_id]
        return []

    def _layer_map(self, layer: Layer) -> dict[str, Any]:
        return {
            "id": layer.id,
            "kind": "layer",
            "name": layer.name,
            "geometry": layer.geometry,
            "visible": layer.visible,
            "opacity": layer.opacity,
            "locked": layer.locked,
            "builtin": is_builtin(layer),
            "builtinKey": layer.metadata.get("builtin", ""),
            "filterable": not is_builtin(layer)
            or layer.metadata["builtin"] == "schools",
            "renderers": list(layer.renderers),
            "style": dict(layer.style),
            "filters": list(layer.filters),
            "filterFields": self._filter_fields(layer),
            "labels": dict(layer.labels),
            "sources": [
                {"id": s, "name": self._manager.sources.get(s).name}
                for s in layer.source_ids
            ],
        }

    def _restore(self) -> None:
        needs_seed = True
        try:
            state = json.loads(self._preferences.ui_state("layerTree"))
        except ValueError:
            state = {}
        if state:
            register_builtin_sources(self._manager)
            try:
                self._manager.load(state)
                add_missing_builtin_layers(self._manager)
                needs_seed = False
            except LayerError as error:
                LOGGER.warning("Se descarta el árbol de capas guardado: %s", error)
        if needs_seed:
            seed_default_layers(self._manager)
