pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

ColumnLayout {
    id: panel
    required property var manager
    readonly property string activeId: manager.active.id ? manager.active.id : ""
    property string draggedId: ""
    property bool historyVisible: false
    readonly property string activeKind: manager.active.kind ? manager.active.kind : ""
    readonly property var kindGlyphs: ({
        group: "▣", point: "●", line: "╱", polygon: "▰", raster: "▦"
    })
    readonly property var focusedItem: Window.window ? Window.window.activeFocusItem : null
    readonly property bool shortcutsEnabled:
        visible && !(focusedItem && focusedItem.selectedText !== undefined)
    objectName: "layersPanel"
    spacing: 6

    Shortcut {
        objectName: "layersUndoShortcut"
        sequences: [StandardKey.Undo]
        enabled: panel.shortcutsEnabled && panel.manager.canUndo
        onActivated: panel.manager.undo()
    }

    Shortcut {
        objectName: "layersRedoShortcut"
        sequences: [StandardKey.Redo, "Ctrl+Y"]
        enabled: panel.shortcutsEnabled && panel.manager.canRedo
        onActivated: panel.manager.redo()
    }

    Shortcut {
        objectName: "layersNewGroupShortcut"
        sequence: "Ctrl+Shift+N"
        enabled: panel.shortcutsEnabled
        onActivated: panel.manager.createGroup(
            "Nuevo grupo", panel.activeKind === "group" ? panel.activeId : "")
    }

    Shortcut {
        objectName: "layersAddLayerShortcut"
        sequence: "Ctrl+Shift+L"
        enabled: panel.shortcutsEnabled
        onActivated: addMenu.popup()
    }

    Shortcut {
        objectName: "layersHistoryShortcut"
        sequence: "Ctrl+H"
        enabled: panel.shortcutsEnabled
        onActivated: panel.historyVisible = !panel.historyVisible
    }

    Shortcut {
        objectName: "layersDeleteShortcut"
        sequences: [StandardKey.Delete]
        enabled: panel.shortcutsEnabled && panel.activeId.length > 0
        onActivated: panel.manager.remove(panel.activeId, "delete_children")
    }

    Shortcut {
        objectName: "layersRenameShortcut"
        sequence: "F2"
        enabled: panel.shortcutsEnabled && panel.activeId.length > 0
        onActivated: {
            renameField.text = panel.manager.active.name
            renameDialog.targetId = panel.activeId
            renameDialog.open()
        }
    }

    Shortcut {
        objectName: "layersMoveUpShortcut"
        sequence: "Alt+Up"
        enabled: panel.shortcutsEnabled && panel.activeId.length > 0
        onActivated: panel.manager.moveWithinParent(panel.activeId, -1)
    }

    Shortcut {
        objectName: "layersMoveDownShortcut"
        sequence: "Alt+Down"
        enabled: panel.shortcutsEnabled && panel.activeId.length > 0
        onActivated: panel.manager.moveWithinParent(panel.activeId, 1)
    }

    Shortcut {
        objectName: "layersToggleVisibleShortcut"
        sequence: "Space"
        enabled: panel.shortcutsEnabled && panel.activeId.length > 0
            && !(panel.focusedItem && panel.focusedItem.checkable !== undefined)
        onActivated: panel.manager.setVisible(
            panel.activeId, !panel.manager.active.visible)
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 6

        StyledButton {
            objectName: "layersAddGroupButton"
            Layout.fillWidth: true
            text: "Nuevo grupo"
            variant: "map"
            Accessible.name: text
            onClicked: panel.manager.createGroup(
                "Nuevo grupo", panel.activeKind === "group" ? panel.activeId : "")
        }

        StyledButton {
            objectName: "layersAddLayerButton"
            Layout.fillWidth: true
            text: "Agregar capa"
            variant: "map"
            Accessible.name: text
            onClicked: addMenu.popup()
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 6

        StyledButton {
            objectName: "layersUndoButton"
            variant: "map"
            text: ""
            iconName: "undo"
            enabled: panel.manager.canUndo
            Accessible.name: panel.manager.undoLabel
                ? "Deshacer: " + panel.manager.undoLabel : "Deshacer"
            ToolTip.visible: hovered
            ToolTip.text: Accessible.name + " (Ctrl+Z)"
            onClicked: panel.manager.undo()
        }

        StyledButton {
            objectName: "layersRedoButton"
            variant: "map"
            text: ""
            iconName: "redo"
            enabled: panel.manager.canRedo
            Accessible.name: panel.manager.redoLabel
                ? "Rehacer: " + panel.manager.redoLabel : "Rehacer"
            ToolTip.visible: hovered
            ToolTip.text: Accessible.name + " (Ctrl+Y)"
            onClicked: panel.manager.redo()
        }

        StyledButton {
            objectName: "layersHistoryButton"
            variant: "map"
            text: ""
            iconName: "history"
            checkable: true
            Accessible.name: "Historial de cambios"
            ToolTip.visible: hovered
            ToolTip.text: Accessible.name
            onClicked: panel.historyVisible = checked
        }

        StyledButton {
            objectName: "layersResetLayoutButton"
            variant: "map"
            text: ""
            iconName: "restart_alt"
            Accessible.name: "Restablecer la ubicación de grupos y capas"
            ToolTip.visible: hovered
            ToolTip.text: Accessible.name
            onClicked: panel.manager.resetLayout()
        }

        Item { Layout.fillWidth: true }
    }

    Rectangle {
        objectName: "layersHistoryList"
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(Math.max(historyView.contentHeight, 30), 160) + 2
        visible: panel.historyVisible
        radius: EduStyle.Style.controlRadius
        color: EduStyle.Style.surfaceColor
        border.color: EduStyle.Style.borderColor

        Label {
            anchors.centerIn: parent
            visible: historyView.count === 0
            text: "Aún no hay cambios."
            color: EduStyle.Style.mutedTextColor
        }

        ListView {
            id: historyView
            anchors.fill: parent
            anchors.margins: 1
            clip: true
            model: panel.manager.history
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            onCountChanged: positionViewAtEnd()
            delegate: ItemDelegate {
                id: historyItem
                required property int index
                required property var modelData
                width: historyView.width
                height: Math.round(30 * EduStyle.Style.textScale)
                text: (historyItem.index + 1) + ". " + historyItem.modelData.label
                font.pixelSize: EduStyle.Style.bodyFontSize
                opacity: historyItem.modelData.done ? 1 : 0.5
                Accessible.name: historyItem.modelData.label
                    + (historyItem.modelData.done ? "" : " (deshecho)")
                onClicked: panel.manager.goToHistory(historyItem.index + 1)
            }
        }
    }

    Menu {
        id: addMenu

        Instantiator {
            model: panel.manager.sources
            onObjectAdded: (index, object) => addMenu.insertItem(index, object)
            onObjectRemoved: (index, object) => addMenu.removeItem(object)

            MenuItem {
                required property var modelData
                text: "Vista de " + modelData.name
                enabled: modelData.derivable
                onTriggered: panel.manager.createLayer(
                    "Capa de " + modelData.name, modelData.geometry, modelData.id,
                    panel.activeKind === "group" ? panel.activeId : "")
            }
        }
    }

    Label {
        Layout.fillWidth: true
        visible: errorText.text.length > 0
        id: errorText
        color: EduStyle.Style.dangerColor
        wrapMode: Text.WordWrap
        Accessible.role: Accessible.AlertMessage
    }

    Connections {
        target: panel.manager
        function onErrorOccurred(message) {
            errorText.text = message
            errorTimer.restart()
        }
    }

    Timer {
        id: errorTimer
        interval: 5000
        onTriggered: errorText.text = ""
    }

    TreeView {
        id: tree
        objectName: "layersTree"
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(Math.max(contentHeight, 120), 340)
        clip: true
        model: panel.manager.model
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {
            policy: ScrollBar.AlwaysOn
        }

        Component.onCompleted: expandRecursively()

        Connections {
            target: tree.model
            function onModelReset() { Qt.callLater(tree.expandRecursively) }
            function onRowsInserted() { Qt.callLater(tree.expandRecursively) }
        }

        delegate: Item {
            id: entry
            objectName: "layerTreeEntry"
            required property TreeView treeView
            required property int row
            required property bool isTreeNode
            required property bool expanded
            required property bool hasChildren
            required property int depth
            required property string nodeId
            required property string nodeName
            required property string nodeKind
            required property bool nodeVisible
            required property bool nodeEffectiveVisible
            required property bool nodeLocked
            required property string nodeGeometry
            required property string nodeState
            required property string nodeError
            readonly property bool active: panel.activeId === nodeId
            implicitWidth: tree.width
            implicitHeight: Math.round(30 * EduStyle.Style.textScale)

            DropArea {
                anchors.fill: parent
                keys: ["layer-node"]
                onDropped: drop => {
                    const dragged = panel.draggedId
                    if (!dragged || dragged === entry.nodeId)
                        return
                    if (entry.nodeKind === "group")
                        panel.manager.moveInto(dragged, entry.nodeId)
                    else
                        panel.manager.moveBefore(dragged, entry.nodeId)
                }
            }

            Rectangle {
                anchors.fill: parent
                radius: 4
                color: entry.active ? EduStyle.Style.primarySubtleColor : "transparent"
            }

            // Elemento fuera del layout que se mueve con el arrastre y se suelta sobre otras filas.
            Item {
                id: dragProxy
                width: 22
                height: entry.height
                z: 20
                Drag.active: dragArea.drag.active
                Drag.keys: ["layer-node"]
                Drag.hotSpot.x: width / 2
                Drag.hotSpot.y: height / 2
                Rectangle {
                    anchors.fill: parent
                    visible: dragArea.drag.active
                    radius: 4
                    color: EduStyle.Style.primarySubtleColor
                    border.color: EduStyle.Style.primaryColor
                }
            }

            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onClicked: mouse => {
                    panel.manager.select(entry.nodeId)
                    if (mouse.button === Qt.RightButton)
                        contextMenu.popup()
                }
            }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: entry.depth * 14
                spacing: 4

                Label {
                    text: entry.hasChildren ? (entry.expanded ? "▾" : "▸") : " "
                    Layout.preferredWidth: 14
                    color: EduStyle.Style.mutedTextColor
                    TapHandler {
                        onTapped: {
                            panel.manager.setExpanded(entry.nodeId, !entry.expanded)
                            entry.treeView.toggleExpanded(entry.row)
                        }
                    }
                }

                CheckBox {
                    checked: entry.nodeVisible
                    Accessible.name: "Mostrar " + entry.nodeName
                    onToggled: panel.manager.setVisible(entry.nodeId, checked)
                }

                Label {
                    id: dragHandle
                    objectName: "layerGeometryGlyph"
                    text: {
                        if (entry.nodeKind === "group")
                            return panel.kindGlyphs.group
                        if (!entry.nodeGeometry)
                            return ""
                        const glyph = panel.kindGlyphs[entry.nodeGeometry]
                        if (entry.nodeGeometry === "group" || typeof glyph !== "string") {
                            console.warn("Geometría de capa no reconocida: " + entry.nodeGeometry)
                            return "?"
                        }
                        return glyph
                    }
                    color: entry.nodeEffectiveVisible
                        ? EduStyle.Style.textColor : EduStyle.Style.mutedTextColor
                    Layout.preferredWidth: 22
                    horizontalAlignment: Text.AlignHCenter
                    Accessible.name: "Arrastrar " + entry.nodeName

                    MouseArea {
                        id: dragArea
                        anchors.fill: parent
                        cursorShape: Qt.OpenHandCursor
                        preventStealing: true
                        drag.target: dragProxy
                        drag.axis: Drag.YAxis
                        onPressed: {
                            panel.draggedId = entry.nodeId
                            const origin = dragHandle.mapToItem(entry, 0, 0)
                            dragProxy.x = origin.x
                            dragProxy.y = origin.y
                        }
                        onReleased: {
                            dragProxy.Drag.drop()
                            dragProxy.y = 0
                        }
                    }
                }

                Label {
                    Layout.fillWidth: true
                    text: entry.nodeName + (entry.nodeLocked ? " (bloqueada)" : "")
                    elide: Text.ElideRight
                    color: entry.nodeEffectiveVisible
                        ? EduStyle.Style.textColor : EduStyle.Style.mutedTextColor
                    font.italic: !entry.nodeEffectiveVisible
                }

                Label {
                    visible: entry.nodeState !== "ready"
                    text: entry.nodeState === "error" ? "Error"
                        : entry.nodeState === "limited" ? "Límite" : "Cargando"
                    color: entry.nodeState === "error"
                        ? EduStyle.Style.dangerColor : EduStyle.Style.mutedTextColor
                    ToolTip.visible: entry.nodeError.length > 0 && hover.hovered
                    ToolTip.text: entry.nodeError
                    HoverHandler { id: hover }
                }
            }

            Menu {
                id: contextMenu
                MenuItem {
                    text: "Renombrar"
                    onTriggered: {
                        renameField.text = entry.nodeName
                        renameDialog.targetId = entry.nodeId
                        renameDialog.open()
                    }
                }
                MenuItem {
                    text: "Subir"
                    onTriggered: panel.manager.moveWithinParent(entry.nodeId, -1)
                }
                MenuItem {
                    text: "Bajar"
                    onTriggered: panel.manager.moveWithinParent(entry.nodeId, 1)
                }
                MenuItem {
                    text: "Duplicar"
                    enabled: entry.nodeKind === "layer"
                    onTriggered: panel.manager.duplicate(entry.nodeId)
                }
                MenuItem {
                    text: entry.nodeLocked ? "Desbloquear" : "Bloquear"
                    enabled: entry.nodeKind === "layer"
                    onTriggered: panel.manager.setLocked(entry.nodeId, !entry.nodeLocked)
                }
                MenuItem {
                    text: entry.nodeKind === "group" ? "Eliminar grupo y su contenido" : "Eliminar"
                    onTriggered: panel.manager.remove(entry.nodeId, "delete_children")
                }
                MenuItem {
                    text: "Disolver grupo (conservar capas)"
                    visible: entry.nodeKind === "group"
                    height: visible ? implicitHeight : 0
                    onTriggered: panel.manager.remove(entry.nodeId, "move_children_to_parent")
                }
            }
        }
    }

    Dialog {
        id: renameDialog
        property string targetId: ""
        title: "Renombrar"
        modal: true
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: panel.manager.rename(targetId, renameField.text)

        TextField {
            id: renameField
            implicitWidth: 240
            Accessible.name: "Nuevo nombre"
        }
    }
}
