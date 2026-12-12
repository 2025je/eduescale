"""Controlador QML del administrador de capas.

QML nunca toca las entidades del dominio: solo invoca estos slots y lee el
modelo de árbol y los mapas de propiedades de la capa activa.
"""

from __future__ import annotations

import json
import logging
import time
import zlib
from collections.abc import Callable
from datetime import datetime, timezone
from functools import partial
from typing import Any

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot
from PySide6.QtGui import QUndoCommand, QUndoStack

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
    default_layout,
    is_builtin,
    register_builtin_sources,
    seed_default_layers,
)
from eduescale.gui.services.preferences import DesktopPreferencesPort
from eduescale.infrastructure.runtime.type_guard import conforms

LOGGER = logging.getLogger(__name__)
_HISTORY_LIMIT = 100
_SAVED_VIEW_LIMIT = 20
# Cambios seguidos sobre lo mismo (p. ej. arrastrar un deslizador) forman un paso.
_COALESCE_SECONDS = 0.6
ROADS_UNAVAILABLE_MESSAGE = "Descargue la red vial para dibujar las carreteras."
_DERIVED_RENDERERS = {
    "point": ["marker"],
    "line": ["line"],
    "polygon": ["fill", "outline"],
}


def schools_limit_message(limit: int) -> str:
    return (
        f"Hay más de {limit:,} colegios en esta vista; acerque el mapa para mostrarlos."
    ).replace(",", " ")


class _StateCommand(QUndoCommand):
    """Paso del historial: alterna entre dos instantáneas del árbol de capas."""

    def __init__(
        self,
        label: str,
        before: dict[str, Any],
        after: dict[str, Any],
        restore: Callable[[dict[str, Any]], None],
        key: str,
    ) -> None:
        super().__init__(label)
        self._before = before
        self._after = after
        self._restore = restore
        self._key = key
        self._stamp = time.monotonic()
        self._pushed = False

    def id(self) -> int:
        return zlib.crc32(self._key.encode()) & 0x7FFFFFFF if self._key else -1

    def redo(self) -> None:
        if not self._pushed:  # el cambio ya está aplicado al empujar el comando
            self._pushed = True
            return
        self._restore(self._after)

    def undo(self) -> None:
        self._restore(self._before)

    def mergeWith(self, other: QUndoCommand) -> bool:
        if (
            not isinstance(other, _StateCommand)
            or other._key != self._key
            or other._stamp - self._stamp > _COALESCE_SECONDS
        ):
            return False
        self._after = other._after
        self._stamp = other._stamp
        return True


class LayerManagerController(QObject):
    activeChanged = Signal()
    sourcesChanged = Signal()
    scriptReady = Signal(str)
    schoolsVisibleChanged = Signal()
    errorOccurred = Signal(str)
    historyChanged = Signal()
    savedViewsChanged = Signal()

    def __init__(
        self, preferences: DesktopPreferencesPort, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._preferences = preferences
        self._manager = LayerManager()
        self._model = LayerTreeModel(self._manager, self)
        self._map_ready = False
        self._schools_visible = True
        self._undo = QUndoStack(self)
        self._undo.setUndoLimit(_HISTORY_LIMIT)
        self._undo.indexChanged.connect(self.historyChanged)
        self._undo.canUndoChanged.connect(self.historyChanged)
        self._undo.canRedoChanged.connect(self.historyChanged)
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

    @Property(bool, notify=activeChanged)  # type: ignore[arg-type]
    def reachVisible(self) -> bool:
        return any(
            layer.metadata.get("builtin") == "reach"
            and layer.opacity > 0
            and self._manager.effective_visibility(layer.id)
            for layer in self._manager.layers()
        )

    @Property(bool, notify=historyChanged)  # type: ignore[arg-type]
    def canUndo(self) -> bool:
        return self._undo.canUndo()

    @Property(bool, notify=historyChanged)  # type: ignore[arg-type]
    def canRedo(self) -> bool:
        return self._undo.canRedo()

    @Property("QVariantList", notify=historyChanged)  # type: ignore[arg-type]
    def history(self) -> list[dict[str, Any]]:
        """Pasos del más antiguo al más reciente; ``done`` marca los aplicados."""
        applied = self._undo.index()
        return [
            {"label": self._undo.text(row), "done": row < applied}
            for row in range(self._undo.count())
        ]

    @Property(str, notify=historyChanged)  # type: ignore[arg-type]
    def undoLabel(self) -> str:
        return self._undo.undoText()

    @Property(str, notify=historyChanged)  # type: ignore[arg-type]
    def redoLabel(self) -> str:
        return self._undo.redoText()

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

    def track_road_network(self, graph: QObject) -> None:
        """La capa de carreteras solo se dibuja si la red vial está descargada."""
        graph.stateChanged.connect(lambda: self._sync_road_network(graph))  # type: ignore[attr-defined]
        self._sync_road_network(graph)

    def _sync_road_network(self, graph: QObject) -> None:
        sources = self._manager.sources
        try:
            source = sources.get("roads")
            if graph.available:  # type: ignore[attr-defined]
                if source.state != "ready":
                    sources.update("roads")
            elif source.state != "error":
                sources.mark_error("roads", ROADS_UNAVAILABLE_MESSAGE)
        except LayerError as error:
            self._fail(error)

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
        self._run(
            lambda: self._model.create_group(name, self._parent_for(parent_id)),
            label=f"Crear grupo «{name}»",
        )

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

        self._run(create, label=f"Crear capa «{name}»")

    @Slot(str)
    def duplicate(self, layer_id: str) -> None:
        def duplicate() -> None:
            layer = self._manager.layer(layer_id)
            if is_builtin(layer):
                raise LayerError("Las capas integradas no se duplican")
            self._model.reset(lambda: self._manager.duplicate_layer(layer_id))

        self._run(duplicate, label=f"Duplicar «{self._name(layer_id)}»")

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

        self._run(remove, label=f"Eliminar «{self._name(node_id)}»")

    @Slot(str, str)
    def rename(self, node_id: str, name: str) -> None:
        self._run(
            lambda: self._manager.rename(node_id, name),
            label=f"Renombrar «{self._name(node_id)}» a «{name}»",
        )

    @Slot(str, bool)
    def setVisible(self, node_id: str, visible: bool) -> None:
        self._run(
            lambda: self._manager.set_visible(node_id, visible),
            label=f"{'Mostrar' if visible else 'Ocultar'} «{self._name(node_id)}»",
        )

    @Slot(str, bool)
    def setExpanded(self, group_id: str, expanded: bool) -> None:
        self._run(lambda: self._manager.set_expanded(group_id, expanded), record=False)

    @Slot(str, float)
    def setOpacity(self, layer_id: str, opacity: float) -> None:
        self._run(
            lambda: self._manager.set_opacity(layer_id, opacity),
            key=f"opacity:{layer_id}",
            label=f"Opacidad de «{self._name(layer_id)}»",
        )

    @Slot(str, bool)
    def setLocked(self, layer_id: str, locked: bool) -> None:
        self._run(
            lambda: self._manager.set_locked(layer_id, locked),
            label=f"{'Bloquear' if locked else 'Desbloquear'} «{self._name(layer_id)}»",
        )

    @Slot(str, str, "QVariant")
    def setStyle(self, layer_id: str, key: str, value: Any) -> None:
        self._run(
            lambda: self._manager.set_style(layer_id, key, value),
            key=f"style:{layer_id}:{key}",
            label=f"Estilo de «{self._name(layer_id)}»",
        )

    @Slot(str, str)
    def setFilters(self, layer_id: str, filters_json: str) -> None:
        def apply() -> None:
            try:
                filters = json.loads(filters_json or "[]")
            except ValueError as error:
                raise LayerError("Los filtros no son JSON válido") from error
            if not conforms(filters, list[dict[str, Any]]):
                raise LayerError("Los filtros deben ser una lista de objetos")
            self._manager.set_filters(layer_id, filters)

        self._run(apply, label=f"Filtros de «{self._name(layer_id)}»")

    @Slot(str, bool)
    def setLabels(self, layer_id: str, enabled: bool) -> None:
        self._run(
            lambda: self._manager.set_labels(
                layer_id, {"enabled": enabled, "field": "nombre"}
            ),
            label=f"Etiquetas de «{self._name(layer_id)}»",
        )

    @Slot(str, str, int)
    def move(self, node_id: str, parent_id: str, row: int) -> None:
        def move() -> None:
            if not self._model.move_node(node_id, self._parent_for(parent_id), row):
                raise LayerError("Movimiento no permitido")

        self._run(move, label=f"Mover «{self._name(node_id)}»")

    @Slot(str, str)
    def moveBefore(self, node_id: str, target_id: str) -> None:
        def move() -> None:
            parent = self._manager.parent_of(target_id)
            row = parent.children.index(self._manager.find(target_id))
            self._model.move_node(node_id, parent.id, row)

        self._run(move, label=f"Mover «{self._name(node_id)}»")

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
        self._run(
            lambda: self._model.move_node(node_id, parent.id, target),
            label=f"Mover «{self._name(node_id)}»",
        )

    @Slot(str)
    def select(self, node_id: str) -> None:
        self._run(lambda: self._manager.select(node_id or None), record=False)

    @Slot(str)
    def selectBuiltin(self, key: str) -> None:
        for layer in self._manager.layers():
            if layer.metadata.get("builtin") == key:
                self._run(partial(self._manager.select, layer.id), record=False)
                return

    @Slot()
    def undo(self) -> None:
        self._undo.undo()

    @Slot()
    def redo(self) -> None:
        self._undo.redo()

    @Slot(int)
    def goToHistory(self, applied: int) -> None:
        """Deja aplicados exactamente los ``applied`` primeros pasos."""
        self._undo.setIndex(applied)

    @Slot()
    def clearHistory(self) -> None:
        self._undo.clear()

    @Slot()
    def resetLayout(self) -> None:
        """Devuelve grupos y capas integradas a su ubicación inicial."""
        before = self._manager.to_dict()
        try:
            self._apply_state(default_layout(before))
        except LayerError as error:
            self._fail(error)
            return
        self._record("Restablecer ubicación", before)

    @Slot(str, str)
    def associateSource(self, layer_id: str, source_id: str) -> None:
        self._run(
            lambda: self._manager.associate_source(layer_id, source_id),
            label=f"Asociar fuente a «{self._name(layer_id)}»",
        )

    @Slot(str, str)
    def dissociateSource(self, layer_id: str, source_id: str) -> None:
        self._run(
            lambda: self._manager.dissociate_source(layer_id, source_id),
            label=f"Quitar fuente de «{self._name(layer_id)}»",
        )

    @Slot(str)
    def removeSource(self, source_id: str) -> None:
        self._run(
            lambda: self._manager.sources.remove(source_id), label="Eliminar fuente"
        )

    @Slot()
    def save(self) -> None:
        state = json.dumps(self._manager.to_dict())
        if not self._preferences.save_ui_state("layerTree", state):
            LOGGER.error("No se pudo guardar el árbol de capas.")

    # -- vistas guardadas ---------------------------------------------------

    def _read_views(self) -> list[dict[str, Any]]:
        try:
            views = json.loads(self._preferences.ui_state("savedViews")).get("views")
        except ValueError:
            return []
        return views if conforms(views, list[dict[str, Any]]) else []

    def _write_views(self, views: list[dict[str, Any]]) -> bool:
        saved = self._preferences.save_ui_state(
            "savedViews", json.dumps({"views": views})
        )
        if saved:
            self.savedViewsChanged.emit()
        else:
            self._fail(LayerError("No se pudo guardar la vista."))
        return saved

    @Property("QVariantList", notify=savedViewsChanged)  # type: ignore[arg-type]
    def savedViews(self) -> list[str]:
        return [str(view["name"]) for view in self._read_views()]

    @Slot(str, str)
    def saveView(self, name: str, camera_json: str) -> None:
        """Guarda cámara, visibilidad, orden y estilos de capas con un nombre."""
        name = name.strip()[:60]
        if not name:
            return
        try:
            camera = json.loads(camera_json or "{}")
        except ValueError:
            camera = {}
        state = self._manager.to_dict()
        view = {
            "name": name,
            "camera": camera if conforms(camera, dict[str, Any]) else {},
            "tree": state["tree"],
            "active": state.get("active"),
        }
        views = [v for v in self._read_views() if v["name"] != name]
        views.append(view)
        self._write_views(views[-_SAVED_VIEW_LIMIT:])

    @Slot(str, result=str)
    def applyView(self, name: str) -> str:
        """Restaura las capas de la vista y devuelve su cámara (JSON) para el mapa."""
        view = next((v for v in self._read_views() if v["name"] == name), None)
        if view is None:
            return ""
        before = self._manager.to_dict()
        try:
            self._apply_state(
                {**before, "tree": view["tree"], "active": view.get("active")}
            )
        except LayerError as error:
            self._fail(error)
            self._apply_state(before)
            return ""
        self._record(f"Vista «{name}»", before)
        return json.dumps(view.get("camera") or {})

    @Slot(str)
    def deleteView(self, name: str) -> None:
        self._write_views([v for v in self._read_views() if v["name"] != name])

    # -- internos ---------------------------------------------------------

    def _parent_for(self, parent_id: str) -> str:
        if parent_id:
            try:
                self._manager.group(parent_id)
                return parent_id
            except LayerError:
                pass
        return self._manager.root.id

    def _name(self, node_id: str) -> str:
        try:
            return self._manager.find(node_id).name
        except LayerError:
            return ""

    def _run(
        self, action: Any, *, label: str = "Cambio", key: str = "", record: bool = True
    ) -> None:
        before = self._manager.to_dict() if record else None
        try:
            action()
        except LayerError as error:
            self._fail(error)
            return
        if before is None:
            return
        self._record(label, before, key)

    def _record(self, label: str, before: dict[str, Any], key: str = "") -> None:
        after = self._manager.to_dict()
        if after != before:
            self._undo.push(
                _StateCommand(label, before, after, self._restore_state, key)
            )

    def _restore_state(self, state: dict[str, Any]) -> None:
        try:
            self._apply_state(state)
        except LayerError as error:
            self._fail(error)

    def _apply_state(self, state: dict[str, Any]) -> None:
        """Sustituye el árbol y reconstruye el mapa, incluidas las capas propias."""
        for layer in self._manager.layers():
            if not is_builtin(layer):
                for renderer in layer.renderers:
                    self._engine.remove_layer(layer.id, renderer)
        self._model.reset(lambda: self._manager.load(state))
        self._sync.rebuild()
        self.activeChanged.emit()
        self.sourcesChanged.emit()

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
