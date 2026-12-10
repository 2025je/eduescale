"""Modelo de capas geográficas independiente del motor cartográfico.

Las capas son configuraciones visuales: nunca poseen los registros de colegios.
Las fuentes (``DataSource``) solo describen de dónde salen los datos y pueden
ser compartidas por varias capas.
"""

from __future__ import annotations

import copy
import re
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

SCHEMA_VERSION = 3

GeometryType = Literal["point", "line", "polygon", "raster"]
GEOMETRY_TYPES: tuple[str, ...] = ("point", "line", "polygon", "raster")
SOURCE_STATES = ("pending", "loading", "ready", "limited", "error")
DELETE_POLICIES = ("delete_children", "move_children_to_parent")
RENDERERS = ("marker", "label", "highlight", "line", "fill", "outline", "raster")
FILTER_OPERATORS = ("==", "!=", ">", "<", ">=", "<=")


class LayerError(Exception):
    """Error base del administrador de capas."""


class NotFoundError(LayerError):
    pass


class SourceInUseError(LayerError):
    def __init__(self, source_id: str, layer_ids: list[str]) -> None:
        super().__init__(f"La fuente {source_id} es usada por {layer_ids}")
        self.source_id = source_id
        self.layer_ids = layer_ids


class LockedLayerError(LayerError):
    pass


class InvalidMoveError(LayerError):
    pass


def sanitize_filters(filters: list[Any]) -> list[dict[str, Any]]:
    """Valida filtros independientes del motor: {property, op, value}."""
    clean: list[dict[str, Any]] = []
    for item in filters:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("property"), str)
            or not item["property"]
            or item.get("op") not in FILTER_OPERATORS
            or not isinstance(item.get("value"), (str, int, float, bool))
        ):
            raise LayerError(f"Filtro inválido: {item!r}")
        clean.append(
            {"property": item["property"], "op": item["op"], "value": item["value"]}
        )
    return clean


_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
STYLE_KEYS: dict[str, tuple[float, float] | None] = {
    "color": None,
    "fillColor": None,
    "outlineColor": None,
    "size": (1.0, 20.0),
    "width": (0.5, 12.0),
    "outlineWidth": (0.25, 8.0),
}


def sanitize_style_value(key: str, value: Any) -> Any:
    """Valida un valor de estilo de capa; lanza LayerError si no es válido."""
    if key not in STYLE_KEYS:
        raise LayerError(f"Propiedad de estilo desconocida: {key}")
    limits = STYLE_KEYS[key]
    if limits is None:
        if not isinstance(value, str) or not _HEX_COLOR.match(value):
            raise LayerError(f"Color inválido para {key}")
        return value.upper()
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LayerError(f"Número inválido para {key}")
    return min(limits[1], max(limits[0], float(value)))


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


@dataclass
class DataSource:
    id: str
    name: str
    type: str = "geojson"
    format: str = "geojson"
    location: str = ""
    state: str = "pending"
    crs: str = "EPSG:4326"
    version: int = 0
    feature_count: int | None = None
    updated_at: str | None = None
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def available(self) -> bool:
        return self.state in {"ready", "limited"}

    def to_dict(self) -> dict[str, Any]:
        # Solo la descripción: nunca se guardan los datos ni el estado de carga.
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "format": self.format,
            "location": self.location,
            "crs": self.crs,
            "metadata": copy.deepcopy(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DataSource:
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", data["id"])),
            type=str(data.get("type", "geojson")),
            format=str(data.get("format", "geojson")),
            location=str(data.get("location", "")),
            crs=str(data.get("crs", "EPSG:4326")),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass
class Layer:
    id: str
    name: str
    geometry: str = "point"
    source_ids: list[str] = field(default_factory=list)
    renderers: list[str] = field(default_factory=lambda: ["marker"])
    visible: bool = True
    opacity: float = 1.0
    locked: bool = False
    style: dict[str, Any] = field(default_factory=dict)
    filters: list[Any] = field(default_factory=list)
    labels: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    kind: str = field(default="layer", init=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": "layer",
            "id": self.id,
            "name": self.name,
            "geometry": self.geometry,
            "sources": list(self.source_ids),
            "renderers": list(self.renderers),
            "visible": self.visible,
            "opacity": self.opacity,
            "locked": self.locked,
            "style": copy.deepcopy(self.style),
            "filters": copy.deepcopy(self.filters),
            "labels": copy.deepcopy(self.labels),
            "metadata": copy.deepcopy(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Layer:
        geometry = data.get("geometry", "point")
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", data["id"])),
            geometry=geometry if geometry in GEOMETRY_TYPES else "point",
            source_ids=[str(s) for s in data.get("sources", [])],
            renderers=[str(r) for r in data.get("renderers", [])] or ["marker"],
            visible=bool(data.get("visible", True)),
            opacity=_clamp(data.get("opacity", 1.0)),
            locked=bool(data.get("locked", False)),
            style=dict(data.get("style", {})),
            filters=list(data.get("filters", [])),
            labels=dict(data.get("labels", {})),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass
class LayerGroup:
    id: str
    name: str
    visible: bool = True
    expanded: bool = True
    children: list[Layer | LayerGroup] = field(default_factory=list)
    kind: str = field(default="group", init=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": "group",
            "id": self.id,
            "name": self.name,
            "visible": self.visible,
            "expanded": self.expanded,
            "children": [child.to_dict() for child in self.children],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LayerGroup:
        group = cls(
            id=str(data["id"]),
            name=str(data.get("name", data["id"])),
            visible=bool(data.get("visible", True)),
            expanded=bool(data.get("expanded", True)),
        )
        for child in data.get("children", []):
            group.children.append(_node_from_dict(child))
        return group


Node = Layer | LayerGroup


def _node_from_dict(data: dict[str, Any]) -> Node:
    if data.get("kind") == "group":
        return LayerGroup.from_dict(data)
    return Layer.from_dict(data)


def _clamp(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 1.0
    return min(1.0, max(0.0, number))


class MapEnginePort(Protocol):
    """Contrato mínimo que debe cumplir cualquier motor cartográfico."""

    def add_source(self, source: DataSource) -> None: ...
    def update_source(self, source: DataSource) -> None: ...
    def remove_source(self, source_id: str) -> None: ...
    def add_layer(self, layer: Layer, renderer: str, before: str | None) -> None: ...
    def remove_layer(self, layer_id: str, renderer: str) -> None: ...
    def set_visibility(self, layer_id: str, renderer: str, visible: bool) -> None: ...
    def set_opacity(self, layer_id: str, renderer: str, opacity: float) -> None: ...
    def set_style(self, layer: Layer, renderer: str) -> None: ...
    def set_filter(self, layer: Layer, renderer: str) -> None: ...
    def reorder(self, ordered_layer_ids: list[str]) -> None: ...


Listener = Callable[[str, dict[str, Any]], None]


class _Observable:
    def __init__(self) -> None:
        self._listeners: list[Listener] = []

    def subscribe(self, listener: Listener) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _emit(self, event: str, **payload: Any) -> None:
        for listener in list(self._listeners):
            listener(event, payload)


class SourceManager(_Observable):
    """Registro de fuentes compartidas con política de ciclo de vida."""

    def __init__(self) -> None:
        super().__init__()
        self._sources: dict[str, DataSource] = {}
        self._users: dict[str, set[str]] = {}

    def register(self, source: DataSource) -> DataSource:
        """Registra la fuente; reutiliza una existente con igual tipo y ubicación."""
        if source.id in self._sources:
            return self._sources[source.id]
        if source.location:
            for existing in self._sources.values():
                if (existing.type, existing.location) == (source.type, source.location):
                    return existing
        self._sources[source.id] = source
        self._users[source.id] = set()
        self._emit("source_added", source_id=source.id)
        return source

    def get(self, source_id: str) -> DataSource:
        try:
            return self._sources[source_id]
        except KeyError:
            raise NotFoundError(f"Fuente inexistente: {source_id}") from None

    def all(self) -> list[DataSource]:
        return list(self._sources.values())

    def attach(self, source_id: str, layer_id: str) -> None:
        self.get(source_id)
        self._users[source_id].add(layer_id)

    def detach(self, source_id: str, layer_id: str) -> None:
        self._users.get(source_id, set()).discard(layer_id)

    def dependents(self, source_id: str) -> list[str]:
        self.get(source_id)
        return sorted(self._users[source_id])

    def mark_loading(self, source_id: str) -> None:
        source = self.get(source_id)
        source.state = "loading"
        source.error = None
        self._emit("source_state", source_id=source_id)

    def mark_limited(self, source_id: str, message: str) -> None:
        """La fuente tiene datos, pero un límite impide mostrarlos completos."""
        source = self.get(source_id)
        source.state = "limited"
        source.error = message
        self._emit("source_state", source_id=source_id)

    def clear_limit(self, source_id: str) -> None:
        source = self.get(source_id)
        if source.state == "limited":
            source.state = "ready"
            source.error = None
            self._emit("source_state", source_id=source_id)

    def mark_error(self, source_id: str, message: str) -> None:
        source = self.get(source_id)
        source.state = "error"
        source.error = message
        self._emit("source_state", source_id=source_id)

    def update(
        self,
        source_id: str,
        *,
        feature_count: int | None = None,
        updated_at: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> DataSource:
        """Marca la fuente como lista y notifica a todas sus capas dependientes."""
        source = self.get(source_id)
        source.state = "ready"
        source.error = None
        source.version += 1
        if feature_count is not None:
            source.feature_count = feature_count
        if updated_at is not None:
            source.updated_at = updated_at
        if metadata:
            source.metadata.update(metadata)
        self._emit(
            "source_updated",
            source_id=source_id,
            layer_ids=self.dependents(source_id),
        )
        return source

    def remove(self, source_id: str) -> None:
        dependents = self.dependents(source_id)
        if dependents:
            raise SourceInUseError(source_id, dependents)
        del self._sources[source_id]
        del self._users[source_id]
        self._emit("source_removed", source_id=source_id)


class LayerManager(_Observable):
    """Casos de uso del árbol de capas. QML solo habla con este servicio."""

    def __init__(self, sources: SourceManager | None = None) -> None:
        super().__init__()
        self.sources = sources or SourceManager()
        self.root = LayerGroup(id="root", name="root")
        self.active_id: str | None = None

    # -- consulta ---------------------------------------------------------

    def walk(self, group: LayerGroup | None = None) -> Iterator[Node]:
        for child in (group or self.root).children:
            yield child
            if isinstance(child, LayerGroup):
                yield from self.walk(child)

    def layers(self) -> list[Layer]:
        return [node for node in self.walk() if isinstance(node, Layer)]

    def find(self, node_id: str) -> Node:
        if node_id == self.root.id:
            return self.root
        for node in self.walk():
            if node.id == node_id:
                return node
        raise NotFoundError(f"Elemento inexistente: {node_id}")

    def layer(self, layer_id: str) -> Layer:
        node = self.find(layer_id)
        if not isinstance(node, Layer):
            raise NotFoundError(f"{layer_id} no es una capa")
        return node

    def group(self, group_id: str) -> LayerGroup:
        node = self.find(group_id)
        if not isinstance(node, LayerGroup):
            raise NotFoundError(f"{group_id} no es un grupo")
        return node

    def parent_of(self, node_id: str) -> LayerGroup:
        for container in [
            self.root,
            *[n for n in self.walk() if isinstance(n, LayerGroup)],
        ]:
            if any(child.id == node_id for child in container.children):
                return container
        raise NotFoundError(f"Elemento inexistente: {node_id}")

    def effective_visibility(self, node_id: str) -> bool:
        node = self.find(node_id)
        if not node.visible:
            return False
        parent = self.parent_of(node_id)
        while parent is not self.root:
            if not parent.visible:
                return False
            parent = self.parent_of(parent.id)
        return True

    def render_order(self) -> list[str]:
        """Orden de dibujo de abajo hacia arriba.

        El árbol se muestra con lo más alto primero, por lo que la última capa
        del árbol es la que se dibuja primero.
        """
        return [layer.id for layer in reversed(self.layers())]

    # -- grupos y capas ---------------------------------------------------

    def create_group(
        self, name: str, parent_id: str = "root", index: int | None = None
    ) -> LayerGroup:
        group = LayerGroup(id=new_id("group"), name=name.strip() or "Grupo")
        self._insert(group, parent_id, index)
        return group

    def create_layer(
        self,
        name: str,
        geometry: str = "point",
        source_ids: list[str] | None = None,
        *,
        parent_id: str = "root",
        index: int | None = None,
        renderers: list[str] | None = None,
        style: dict[str, Any] | None = None,
        layer_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Layer:
        if geometry not in GEOMETRY_TYPES:
            raise LayerError(f"Geometría no soportada: {geometry}")
        for source_id in source_ids or []:
            self.sources.get(source_id)
        layer = Layer(
            id=layer_id or new_id("layer"),
            name=name.strip() or "Capa",
            geometry=geometry,
            source_ids=list(source_ids or []),
            renderers=list(renderers or [_default_renderer(geometry)]),
            style=dict(style or {}),
            metadata=dict(metadata or {}),
        )
        self._insert(layer, parent_id, index)
        for source_id in layer.source_ids:
            self.sources.attach(source_id, layer.id)
        self._emit("layer_added", layer_id=layer.id)
        return layer

    def duplicate_layer(self, layer_id: str) -> Layer:
        original = self.layer(layer_id)
        parent = self.parent_of(layer_id)
        copy_ = Layer.from_dict({**original.to_dict(), "id": new_id("layer")})
        copy_.name = f"{original.name} (copia)"
        copy_.locked = False
        self._insert(copy_, parent.id, parent.children.index(original) + 1)
        for source_id in copy_.source_ids:
            self.sources.attach(source_id, copy_.id)
        self._emit("layer_added", layer_id=copy_.id)
        return copy_

    def remove_layer(self, layer_id: str) -> None:
        layer = self.layer(layer_id)
        self._ensure_unlocked(layer)
        self._detach_layer(layer)
        self.parent_of(layer_id).children.remove(layer)
        self._emit("layer_removed", layer_id=layer_id, renderers=list(layer.renderers))
        self._fix_active()
        self._emit("structure_changed")

    def remove_group(self, group_id: str, policy: str = "delete_children") -> None:
        if policy not in DELETE_POLICIES:
            raise LayerError(f"Política desconocida: {policy}")
        group = self.group(group_id)
        if group is self.root:
            raise InvalidMoveError("No se puede eliminar la raíz")
        parent = self.parent_of(group_id)
        if policy == "delete_children":
            if any(self._locked_layers(group)):
                raise LockedLayerError("El grupo contiene capas bloqueadas")
            for layer in self._layers_in(group):
                self._detach_layer(layer)
                self._emit(
                    "layer_removed", layer_id=layer.id, renderers=list(layer.renderers)
                )
            parent.children.remove(group)
        else:
            position = parent.children.index(group)
            parent.children[position : position + 1] = group.children
        self._fix_active()
        self._emit("structure_changed")

    def rename(self, node_id: str, name: str) -> None:
        node = self.find(node_id)
        if isinstance(node, Layer):
            self._ensure_unlocked(node)
        node.name = name.strip() or node.name
        self._emit("node_changed", node_id=node_id)

    def can_move(self, node_id: str, parent_id: str) -> bool:
        """Indica si ``move`` aceptaría el movimiento, sin modificar nada."""
        try:
            node = self.find(node_id)
            target = self.group(parent_id)
        except NotFoundError:
            return False
        if node is self.root or (isinstance(node, Layer) and node.locked):
            return False
        return not (
            isinstance(node, LayerGroup)
            and (node is target or any(n is target for n in self.walk(node)))
        )

    def move(self, node_id: str, parent_id: str, index: int | None = None) -> None:
        node = self.find(node_id)
        target = self.group(parent_id)
        if isinstance(node, Layer):
            self._ensure_unlocked(node)
        if not self.can_move(node_id, parent_id):
            raise InvalidMoveError("Movimiento no permitido")
        old_parent = self.parent_of(node_id)
        old_parent.children.remove(node)
        position = (
            len(target.children)
            if index is None
            else max(0, min(index, len(target.children)))
        )
        target.children.insert(position, node)
        self._emit("structure_changed")
        self._emit("order_changed", order=self.render_order())

    def reorder(self, node_id: str, new_index: int) -> None:
        self.move(node_id, self.parent_of(node_id).id, new_index)

    # -- propiedades ------------------------------------------------------

    def set_visible(self, node_id: str, visible: bool) -> None:
        node = self.find(node_id)
        node.visible = bool(visible)
        self._emit("visibility_changed", layer_ids=self._affected_layers(node))

    def set_expanded(self, group_id: str, expanded: bool) -> None:
        self.group(group_id).expanded = bool(expanded)
        self._emit("node_changed", node_id=group_id)

    def set_opacity(self, layer_id: str, opacity: float) -> None:
        layer = self.layer(layer_id)
        self._ensure_unlocked(layer)
        layer.opacity = _clamp(opacity)
        self._emit("opacity_changed", layer_id=layer_id)

    def set_locked(self, layer_id: str, locked: bool) -> None:
        self.layer(layer_id).locked = bool(locked)
        self._emit("node_changed", node_id=layer_id)

    def set_style(self, layer_id: str, key: str, value: Any) -> None:
        layer = self.layer(layer_id)
        self._ensure_unlocked(layer)
        layer.style[key] = sanitize_style_value(key, value)
        self._emit("style_changed", layer_id=layer_id)

    def set_filters(self, layer_id: str, filters: list[Any]) -> None:
        """Los filtros son de la capa; la fuente compartida no se modifica."""
        layer = self.layer(layer_id)
        self._ensure_unlocked(layer)
        layer.filters = sanitize_filters(filters)
        self._emit("filter_changed", layer_id=layer_id)

    def set_labels(self, layer_id: str, labels: dict[str, Any]) -> None:
        layer = self.layer(layer_id)
        self._ensure_unlocked(layer)
        layer.labels = dict(labels)
        self._emit("style_changed", layer_id=layer_id)

    def associate_source(self, layer_id: str, source_id: str) -> None:
        layer = self.layer(layer_id)
        self._ensure_unlocked(layer)
        self.sources.get(source_id)
        if source_id not in layer.source_ids:
            layer.source_ids.append(source_id)
            self.sources.attach(source_id, layer_id)
            self._emit("sources_changed", layer_id=layer_id)

    def dissociate_source(self, layer_id: str, source_id: str) -> None:
        """Quita solo la referencia; la fuente sigue registrada."""
        layer = self.layer(layer_id)
        self._ensure_unlocked(layer)
        if source_id in layer.source_ids:
            layer.source_ids.remove(source_id)
            self.sources.detach(source_id, layer_id)
            self._emit("sources_changed", layer_id=layer_id)

    def select(self, node_id: str | None) -> None:
        if node_id is not None:
            self.find(node_id)
        self.active_id = node_id
        self._emit("selection_changed", node_id=node_id)

    # -- persistencia -----------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        used = {s for layer in self.layers() for s in layer.source_ids}
        return {
            "schema": SCHEMA_VERSION,
            "sources": [s.to_dict() for s in self.sources.all() if s.id in used],
            "tree": [child.to_dict() for child in self.root.children],
            "active": self.active_id,
        }

    def load(self, data: dict[str, Any]) -> None:
        """Reemplaza el árbol; ignora datos de versiones desconocidas."""
        if not isinstance(data, dict) or data.get("schema") != SCHEMA_VERSION:
            raise LayerError("Esquema de capas no soportado")
        for layer in self.layers():
            self._detach_layer(layer)
        self.root.children = []
        for raw in data.get("sources", []):
            self.sources.register(DataSource.from_dict(raw))
        for raw in data.get("tree", []):
            self.root.children.append(_node_from_dict(raw))
        for layer in self.layers():
            layer.source_ids = [s for s in layer.source_ids if self._has_source(s)]
            for source_id in layer.source_ids:
                self.sources.attach(source_id, layer.id)
        active = data.get("active")
        self.active_id = active if any(n.id == active for n in self.walk()) else None
        self._emit("structure_changed")
        self._emit("order_changed", order=self.render_order())

    # -- internos ---------------------------------------------------------

    def _has_source(self, source_id: str) -> bool:
        try:
            self.sources.get(source_id)
        except NotFoundError:
            return False
        return True

    def _insert(self, node: Node, parent_id: str, index: int | None) -> None:
        parent = self.group(parent_id)
        position = (
            len(parent.children)
            if index is None
            else max(0, min(index, len(parent.children)))
        )
        parent.children.insert(position, node)
        self._emit("structure_changed")

    def _detach_layer(self, layer: Layer) -> None:
        for source_id in layer.source_ids:
            self.sources.detach(source_id, layer.id)

    def _layers_in(self, group: LayerGroup) -> list[Layer]:
        return [n for n in self.walk(group) if isinstance(n, Layer)]

    def _locked_layers(self, group: LayerGroup) -> Iterator[Layer]:
        return (layer for layer in self._layers_in(group) if layer.locked)

    def _affected_layers(self, node: Node) -> list[str]:
        if isinstance(node, Layer):
            return [node.id]
        return [layer.id for layer in self._layers_in(node)]

    def _fix_active(self) -> None:
        if self.active_id and not any(n.id == self.active_id for n in self.walk()):
            self.active_id = None

    @staticmethod
    def _ensure_unlocked(layer: Layer) -> None:
        if layer.locked:
            raise LockedLayerError(f"La capa {layer.name} está bloqueada")


def _default_renderer(geometry: str) -> str:
    return {"point": "marker", "line": "line", "polygon": "fill", "raster": "raster"}[
        geometry
    ]


class LayerEngineSync:
    """Mantiene el motor cartográfico alineado con el estado lógico."""

    def __init__(
        self,
        manager: LayerManager,
        engine: MapEnginePort,
        on_error: Callable[[str, Exception], None] | None = None,
    ) -> None:
        self._manager = manager
        self._engine = engine
        self._on_error = on_error or (lambda _op, _err: None)
        self._registered_sources: set[str] = set()
        self._rendered: set[str] = set()
        manager.subscribe(self._on_layer_event)
        manager.sources.subscribe(self._on_source_event)

    def rebuild(self) -> None:
        """Reconstruye todo, p. ej. tras recargar el estilo del mapa."""
        self._registered_sources.clear()
        self._rendered.clear()
        for source in self._manager.sources.all():
            if source.available:
                self._add_source(source)
        for layer in self._manager.layers():
            self._render_layer(layer)
        self._push_order()

    def _guard(self, operation: str, action: Callable[..., Any], *args: Any) -> None:
        try:
            action(*args)
        except Exception as error:  # noqa: BLE001 - el motor no debe romper el dominio
            self._on_error(operation, error)

    def _add_source(self, source: DataSource) -> None:
        self._guard("add_source", self._engine.add_source, source)
        self._registered_sources.add(source.id)

    def _render_layer(self, layer: Layer) -> None:
        if layer.id in self._rendered:
            return
        self._rendered.add(layer.id)
        for renderer in layer.renderers:
            self._guard("add_layer", self._engine.add_layer, layer, renderer, None)
            visible = self._manager.effective_visibility(layer.id)
            self._guard(
                "set_visibility",
                self._engine.set_visibility,
                layer.id,
                renderer,
                visible,
            )
            self._guard(
                "set_opacity",
                self._engine.set_opacity,
                layer.id,
                renderer,
                layer.opacity,
            )
            self._guard("set_style", self._engine.set_style, layer, renderer)
            self._guard("set_filter", self._engine.set_filter, layer, renderer)

    def _push_order(self) -> None:
        self._guard("reorder", self._engine.reorder, self._manager.render_order())

    def _on_source_event(self, event: str, payload: dict[str, Any]) -> None:
        source_id = payload["source_id"]
        if event == "source_updated":
            source = self._manager.sources.get(source_id)
            if source_id in self._registered_sources:
                self._guard("update_source", self._engine.update_source, source)
            else:
                self._add_source(source)
            for layer_id in payload["layer_ids"]:
                self._render_layer(self._manager.layer(layer_id))
        elif event == "source_removed" and source_id in self._registered_sources:
            self._registered_sources.discard(source_id)
            self._guard("remove_source", self._engine.remove_source, source_id)

    def _on_layer_event(self, event: str, payload: dict[str, Any]) -> None:
        if event == "layer_added":
            self._render_layer(self._manager.layer(payload["layer_id"]))
            self._push_order()
        elif event == "layer_removed":
            layer_id = payload["layer_id"]
            self._rendered.discard(layer_id)
            for renderer in payload["renderers"]:
                self._guard(
                    "remove_layer", self._engine.remove_layer, layer_id, renderer
                )
        elif event == "order_changed":
            self._guard("reorder", self._engine.reorder, payload["order"])
        elif event == "visibility_changed":
            for layer_id in payload["layer_ids"]:
                layer = self._manager.layer(layer_id)
                visible = self._manager.effective_visibility(layer_id)
                for renderer in layer.renderers:
                    self._guard(
                        "set_visibility",
                        self._engine.set_visibility,
                        layer_id,
                        renderer,
                        visible,
                    )
        elif event in {"opacity_changed", "style_changed", "filter_changed"}:
            layer = self._manager.layer(payload["layer_id"])
            for renderer in layer.renderers:
                if event == "opacity_changed":
                    self._guard(
                        "set_opacity",
                        self._engine.set_opacity,
                        layer.id,
                        renderer,
                        layer.opacity,
                    )
                elif event == "style_changed":
                    self._guard("set_style", self._engine.set_style, layer, renderer)
                else:
                    self._guard("set_filter", self._engine.set_filter, layer, renderer)
