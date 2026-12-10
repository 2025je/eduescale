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
    readonly property string activeKind: manager.active.kind ? manager.active.kind : ""
    readonly property var kindGlyphs: ({
        group: "▣", point: "●", line: "╱", polygon: "▰", raster: "▦"
    })
    objectName: "layersPanel"
    spacing: 6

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
            implicitHeight: 30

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
                    text: entry.nodeKind === "group"
                        ? panel.kindGlyphs.group : panel.kindGlyphs[entry.nodeGeometry]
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
