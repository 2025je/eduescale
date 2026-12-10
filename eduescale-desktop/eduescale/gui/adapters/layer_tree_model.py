"""Modelo jerárquico de capas para QML (QAbstractItemModel).

Las mutaciones estructurales pasan por este modelo para emitir correctamente
beginInsertRows/beginRemoveRows/beginMoveRows; el dominio sigue siendo la
fuente de verdad.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import (
    QAbstractItemModel,
    QByteArray,
    QMimeData,
    QModelIndex,
    QPersistentModelIndex,
    Qt,
)

from eduescale.domain.layers import (
    Layer,
    LayerGroup,
    LayerManager,
    Node,
)

NODE_MIME = "application/x-eduescale-layer-node"

_ROLE_NAMES = (
    "nodeId",
    "nodeName",
    "nodeKind",
    "nodeVisible",
    "nodeEffectiveVisible",
    "nodeOpacity",
    "nodeLocked",
    "nodeGeometry",
    "nodeExpanded",
    "nodeState",
    "nodeError",
    "nodeBuiltin",
)
_ROLES = {Qt.ItemDataRole.UserRole + 1 + i: name for i, name in enumerate(_ROLE_NAMES)}
_CHANGE_EVENTS = {
    "node_changed",
    "visibility_changed",
    "opacity_changed",
    "style_changed",
    "filter_changed",
    "sources_changed",
    "source_state",
    "source_updated",
}


class LayerTreeModel(QAbstractItemModel):
    def __init__(self, manager: LayerManager, parent: Any = None) -> None:
        super().__init__(parent)
        self._manager = manager
        self._busy = False
        manager.subscribe(self._on_layer_event)
        manager.sources.subscribe(self._on_layer_event)

    # -- API de Qt --------------------------------------------------------

    def roleNames(self) -> dict[int, QByteArray]:
        return {role: QByteArray(name.encode()) for role, name in _ROLES.items()}

    def _group(self, index: QModelIndex | QPersistentModelIndex) -> LayerGroup:
        if index.isValid():
            node = index.internalPointer()
            if isinstance(node, LayerGroup):
                return node
        return self._manager.root

    def index(
        self,
        row: int,
        column: int,
        parent: QModelIndex | QPersistentModelIndex = QModelIndex(),  # noqa: B008
    ) -> QModelIndex:
        group = self._group(parent)
        if column != 0 or row < 0 or row >= len(group.children):
            return QModelIndex()
        return self.createIndex(row, 0, group.children[row])

    def parent(self, child: QModelIndex | QPersistentModelIndex | None = None) -> Any:  # type: ignore[override]
        if child is None:
            return super().parent()
        if not child.isValid():
            return QModelIndex()
        owner = self._manager.parent_of(child.internalPointer().id)
        return self._index_of_group(owner)

    def rowCount(
        self,
        parent: QModelIndex | QPersistentModelIndex = QModelIndex(),  # noqa: B008
    ) -> int:
        if parent.isValid() and not isinstance(parent.internalPointer(), LayerGroup):
            return 0
        return len(self._group(parent).children)

    def columnCount(
        self,
        parent: QModelIndex | QPersistentModelIndex = QModelIndex(),  # noqa: B008
    ) -> int:
        return 1

    def data(self, index: QModelIndex | QPersistentModelIndex, role: int = 0) -> Any:
        if not index.isValid():
            return None
        node: Node = index.internalPointer()
        if role == Qt.ItemDataRole.DisplayRole:
            return node.name
        name = _ROLES.get(role)
        if name is None:
            return None
        return self._value(node, name)

    def flags(self, index: QModelIndex | QPersistentModelIndex) -> Qt.ItemFlag:
        base = (
            Qt.ItemFlag.ItemIsEnabled
            | Qt.ItemFlag.ItemIsSelectable
            | Qt.ItemFlag.ItemIsDropEnabled
        )
        if index.isValid():
            return base | Qt.ItemFlag.ItemIsDragEnabled
        return Qt.ItemFlag.ItemIsDropEnabled

    def supportedDropActions(self) -> Qt.DropAction:
        return Qt.DropAction.MoveAction

    def mimeTypes(self) -> list[str]:
        return [NODE_MIME]

    def mimeData(self, indexes: Any) -> QMimeData:
        data = QMimeData()
        ids = [i.internalPointer().id for i in indexes if i.isValid()]
        data.setData(NODE_MIME, QByteArray("\n".join(ids).encode()))
        return data

    def dropMimeData(
        self,
        data: QMimeData,
        action: Qt.DropAction,
        row: int,
        column: int,
        parent: QModelIndex | QPersistentModelIndex,
    ) -> bool:
        if action != Qt.DropAction.MoveAction or not data.hasFormat(NODE_MIME):
            return False
        target = self._group(parent)
        position = row if row >= 0 else len(target.children)
        moved = False
        for node_id in bytes(data.data(NODE_MIME).data()).decode().split("\n"):
            moved = self.move_node(node_id, target.id, position) or moved
        return moved

    # -- operaciones estructurales ------------------------------------------

    def create_group(self, name: str, parent_id: str) -> LayerGroup:
        parent = self._manager.group(parent_id)
        return self._insert(
            parent,
            lambda: self._manager.create_group(name, parent_id),  # type: ignore[arg-type,return-value]
        )

    def create_layer(self, parent_id: str, factory: Any) -> Layer:
        """``factory(parent_id, index)`` debe crear la capa al final del grupo."""
        parent = self._manager.group(parent_id)
        return self._insert(parent, lambda: factory(parent_id, len(parent.children)))

    def remove_node(self, node_id: str, policy: str = "delete_children") -> None:
        node = self._manager.find(node_id)
        parent = self._manager.parent_of(node_id)
        row = parent.children.index(node)
        if isinstance(node, LayerGroup) and policy != "delete_children":
            self.reset(lambda: self._manager.remove_group(node_id, policy))
            return
        parent_index = self._index_of_group(parent)
        self._busy = True
        try:
            self.beginRemoveRows(parent_index, row, row)
            try:
                if isinstance(node, LayerGroup):
                    self._manager.remove_group(node_id, policy)
                else:
                    self._manager.remove_layer(node_id)
            finally:
                self.endRemoveRows()
        finally:
            self._busy = False

    def move_node(self, node_id: str, parent_id: str, row: int) -> bool:
        if not self._manager.can_move(node_id, parent_id):
            return False
        node = self._manager.find(node_id)
        source = self._manager.parent_of(node_id)
        target = self._manager.group(parent_id)
        source_row = source.children.index(node)
        destination = max(0, min(row, len(target.children)))
        if source is target and destination in (source_row, source_row + 1):
            return False
        manager_index = (
            destination - 1
            if source is target and destination > source_row
            else destination
        )
        self._busy = True
        try:
            if not self.beginMoveRows(
                self._index_of_group(source),
                source_row,
                source_row,
                self._index_of_group(target),
                destination,
            ):
                return False
            try:
                self._manager.move(node_id, parent_id, manager_index)
            finally:
                self.endMoveRows()
        finally:
            self._busy = False
        return True

    def reset(self, action: Any) -> None:
        """Ejecuta ``action`` reconstruyendo el modelo completo."""
        self.beginResetModel()
        self._busy = True
        try:
            action()
        finally:
            self._busy = False
            self.endResetModel()

    # -- internos ---------------------------------------------------------

    def _insert(self, parent: LayerGroup, create: Any) -> Any:
        row = len(parent.children)
        self._busy = True
        try:
            self.beginInsertRows(self._index_of_group(parent), row, row)
            try:
                return create()
            finally:
                self.endInsertRows()
        finally:
            self._busy = False

    def _index_of_group(self, group: LayerGroup) -> QModelIndex:
        if group is self._manager.root:
            return QModelIndex()
        owner = self._manager.parent_of(group.id)
        return self.createIndex(owner.children.index(group), 0, group)

    def _index_of(self, node: Node) -> QModelIndex:
        owner = self._manager.parent_of(node.id)
        return self.createIndex(owner.children.index(node), 0, node)

    def _value(self, node: Node, name: str) -> Any:
        manager = self._manager
        if name == "nodeId":
            return node.id
        if name == "nodeName":
            return node.name
        if name == "nodeKind":
            return node.kind
        if name == "nodeVisible":
            return node.visible
        if name == "nodeEffectiveVisible":
            return manager.effective_visibility(node.id)
        if name == "nodeExpanded":
            return node.expanded if isinstance(node, LayerGroup) else False
        if isinstance(node, LayerGroup):
            return {
                "nodeOpacity": 1.0,
                "nodeLocked": False,
                "nodeGeometry": "",
                "nodeState": "ready",
                "nodeError": "",
                "nodeBuiltin": False,
            }[name]
        if name == "nodeOpacity":
            return node.opacity
        if name == "nodeLocked":
            return node.locked
        if name == "nodeGeometry":
            return node.geometry
        if name == "nodeBuiltin":
            return "builtin" in node.metadata
        sources = []
        for source_id in node.source_ids:
            try:
                sources.append(manager.sources.get(source_id))
            except Exception:  # noqa: BLE001 - referencia rota: se muestra como error
                return "error" if name == "nodeState" else "Fuente no disponible"
        if name == "nodeError":
            return next((s.error or "" for s in sources if s.error), "")
        for state in ("error", "loading", "pending", "limited"):
            if any(s.state == state for s in sources):
                return state
        return "ready"

    def _on_layer_event(self, event: str, payload: dict[str, Any]) -> None:
        if event == "structure_changed":
            return  # lo notifica la operación del modelo que lo provocó
        if event not in _CHANGE_EVENTS or self._busy:
            return
        nodes: list[Node] = list(self._manager.walk())
        if not nodes:
            return
        # La visibilidad efectiva de los descendientes cambia con la del grupo.
        for node in nodes:
            index = self._index_of(node)
            self.dataChanged.emit(index, index)
