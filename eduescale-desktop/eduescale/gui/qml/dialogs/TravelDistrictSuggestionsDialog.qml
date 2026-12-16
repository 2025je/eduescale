pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0

StyledDialog {
    id: root
    objectName: "travelDistrictSuggestionsDialog"
    required property var host
    signal applyRequested(var codes)
    property string errorMessage: ""
    property string metricsError: ""
    property bool minimized: false
    property var metricsController: null
    property point dragStartGlobal: Qt.point(0, 0)
    property real dragStartX: 0
    property real dragStartY: 0
    readonly property int selectedDistrictCount: root.host.travelDistrictSuggestionModel.selectedCount
    title: "Distritos dentro del área de alcance"
    modal: true
    width: Math.min(root.host.width - 40, 760)
    height: Math.min(root.host.height - 40, 620)
    x: Math.max(0, (parent.width - width) / 2)
    y: Math.max(0, (parent.height - height) / 2)
    standardButtons: Dialog.NoButton
    closePolicy: Popup.CloseOnPressOutside

    Shortcut {
        objectName: "travelDistrictMinimizeShortcut"
        sequence: "Escape"
        enabled: root.visible
        onActivated: root.host.minimizeTravelDistrictSuggestions()
    }

    Shortcut {
        objectName: "travelDistrictToggleAllShortcut"
        sequence: "Ctrl+Shift+A"
        enabled: root.visible && root.host.travelDistrictSuggestionModel.count > 0
        onActivated: {
            const model = root.host.travelDistrictSuggestionModel;
            const select = root.selectedDistrictCount < model.count;
            for (let index = 0; index < model.count; index++)
                model.setRoleData(index, "selected", select);
        }
    }
    header: Rectangle {
        objectName: "travelDistrictSuggestionsDialogDragHeader"
        implicitHeight: 48
        color: root.host.subtleSurfaceColor

        Label {
            anchors.fill: parent
            anchors.leftMargin: 16
            text: root.title
            color: root.host.textColor
            font.pixelSize: root.host.sectionTitleFontSize
            font.weight: Font.DemiBold
            verticalAlignment: Text.AlignVCenter
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: root.host.borderColor
        }

        MouseArea {
            id: travelDistrictDialogDragHandle
            anchors.fill: parent
            cursorShape: pressed
                ? Qt.ClosedHandCursor
                : containsMouse ? Qt.OpenHandCursor : Qt.ArrowCursor
            onPressed: function(mouse) {
                root.dragStartX =
                    root.x;
                root.dragStartY =
                    root.y;
                root.dragStartGlobal =
                    mapToGlobal(Qt.point(mouse.x, mouse.y));
            }
            onPositionChanged: function(mouse) {
                if (!pressed)
                    return;
                var pointer = mapToGlobal(Qt.point(mouse.x, mouse.y));
                var maximumX = Math.max(
                    0,
                    root.parent.width
                        - root.width
                );
                var maximumY = Math.max(
                    0,
                    root.parent.height
                        - root.height
                );
                root.x = Math.max(
                    0,
                    Math.min(
                        maximumX,
                        root.dragStartX
                            + pointer.x
                            - root.dragStartGlobal.x
                    )
                );
                root.y = Math.max(
                    0,
                    Math.min(
                        maximumY,
                        root.dragStartY
                            + pointer.y
                            - root.dragStartGlobal.y
                    )
                );
            }
        }

        StyledButton {
            objectName: "minimizeTravelDistrictSuggestionsButton"
            variant: "secondary"
            text: "–"
            anchors.right: parent.right
            anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            Accessible.name: "Minimizar listado de distritos"
            onClicked: root.host.minimizeTravelDistrictSuggestions()
        }
    }
    onClosed: {
        if (minimized)
            return;
        if (metricsController)
            metricsController.cancelDistrictMetrics();
        metricsController = null;
    }

    Connections {
        target: root.metricsController
        function onStateChanged() {
            root.host.syncTravelDistrictMetrics();
        }
    }

    contentItem: ColumnLayout {
        spacing: 10

        Label {
            objectName: "travelDistrictSuggestionMessage"
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: root.errorMessage.length
                ? root.errorMessage
                : "Se encontraron " + root.host.travelDistrictSuggestionModel.count
                    + " distritos. Desmarca los que no quieras incluir."
            color: root.host.textColor
        }

        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: "Distancia y tiempo estimados desde el origen hasta un punto "
                + "interior representativo de cada distrito."
            color: root.host.mutedTextColor
            font.pixelSize: root.host.smallFontSize
        }

        Label {
            objectName: "travelDistrictMetricsInfo"
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: root.metricsError.length > 0
                || (root.metricsController
                    && (!root.metricsController.roadGraph.supported
                        || !root.metricsController.roadGraph.available))
            text: root.metricsError.length
                ? root.metricsError
                : !root.metricsController
                ? ""
                : !root.metricsController.roadGraph.supported
                ? "El cálculo por carretera requiere Python 3.12 o superior."
                : !root.metricsController.roadGraph.available
                ? "Descarga la red vial para obtener las métricas por carretera."
                : ""
            color: root.host.mutedTextColor
            font.pixelSize: root.host.smallFontSize
        }

        RowLayout {
            Layout.fillWidth: true
            visible: root.host.travelDistrictSuggestionModel.count > 0

            StyledButton {
                variant: "secondary"
                text: "Seleccionar todos"
                onClicked: {
                    for (let index = 0; index < root.host.travelDistrictSuggestionModel.count; index++)
                        root.host.travelDistrictSuggestionModel.setRoleData(index, "selected", true);
                }
            }

            StyledButton {
                variant: "secondary"
                text: "Deseleccionar todos"
                onClicked: {
                    for (let index = 0; index < root.host.travelDistrictSuggestionModel.count; index++)
                        root.host.travelDistrictSuggestionModel.setRoleData(index, "selected", false);
                }
            }

            Item { Layout.fillWidth: true }
            Label {
                text: root.selectedDistrictCount
                    + " seleccionados"
                color: root.host.mutedTextColor
            }
        }

        RowLayout {
            objectName: "travelDistrictSuggestionTableHeader"
            Layout.fillWidth: true
            Layout.rightMargin: suggestionScrollBar.visible ? suggestionScrollBar.width + 4 : 0
            visible: root.host.travelDistrictSuggestionModel.count > 0
            spacing: 6

            Label {
                Layout.fillWidth: true
                Layout.minimumWidth: 180
                Layout.preferredWidth: 240
                text: "Distrito"
                font.weight: Font.DemiBold
                color: root.host.mutedTextColor
            }
            Button {
                id: straightDistanceSortButton
                objectName: "travelDistrictSortStraightDistance"
                Layout.minimumWidth: 58
                Layout.preferredWidth: 72
                flat: true
                padding: 0
                text: root.host.travelDistrictSortHeaderText(
                    "Recta\nkm", "straightDistanceSortValue"
                )
                Accessible.name: "Ordenar por distancia en línea recta"
                contentItem: Label {
                    text: straightDistanceSortButton.text
                    color: root.host.mutedTextColor
                    font.pixelSize: root.host.bodyFontSize
                    font.weight: Font.DemiBold
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.WordWrap
                }
                onClicked: root.host.sortTravelDistrictSuggestions(
                    "straightDistanceSortValue"
                )
            }
            Button {
                id: straightDurationSortButton
                objectName: "travelDistrictSortStraightDuration"
                Layout.minimumWidth: 58
                Layout.preferredWidth: 72
                flat: true
                padding: 0
                text: root.host.travelDistrictSortHeaderText(
                    "Recta\ntiempo", "straightDurationSortValue"
                )
                Accessible.name: "Ordenar por tiempo en línea recta"
                contentItem: Label {
                    text: straightDurationSortButton.text
                    color: root.host.mutedTextColor
                    font.pixelSize: root.host.bodyFontSize
                    font.weight: Font.DemiBold
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.WordWrap
                }
                onClicked: root.host.sortTravelDistrictSuggestions(
                    "straightDurationSortValue"
                )
            }
            Button {
                id: roadDistanceSortButton
                objectName: "travelDistrictSortRoadDistance"
                Layout.minimumWidth: 58
                Layout.preferredWidth: 82
                flat: true
                padding: 0
                text: root.host.travelDistrictSortHeaderText(
                    "Carretera\nkm", "roadDistanceSortValue"
                )
                Accessible.name: "Ordenar por distancia por carretera"
                contentItem: Label {
                    text: roadDistanceSortButton.text
                    color: root.host.mutedTextColor
                    font.pixelSize: root.host.bodyFontSize
                    font.weight: Font.DemiBold
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.WordWrap
                }
                onClicked: root.host.sortTravelDistrictSuggestions(
                    "roadDistanceSortValue"
                )
            }
            Button {
                id: roadDurationSortButton
                objectName: "travelDistrictSortRoadDuration"
                Layout.minimumWidth: 58
                Layout.preferredWidth: 82
                flat: true
                padding: 0
                text: root.host.travelDistrictSortHeaderText(
                    "Carretera\ntiempo", "roadDurationSortValue"
                )
                Accessible.name: "Ordenar por tiempo por carretera"
                contentItem: Label {
                    text: roadDurationSortButton.text
                    color: root.host.mutedTextColor
                    font.pixelSize: root.host.bodyFontSize
                    font.weight: Font.DemiBold
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.WordWrap
                }
                onClicked: root.host.sortTravelDistrictSuggestions(
                    "roadDurationSortValue"
                )
            }
        }

        ListView {
            objectName: "travelDistrictSuggestionList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 160
            Layout.preferredHeight: 360
            clip: true
            visible: root.host.travelDistrictSuggestionModel.count > 0
            model: root.host.travelDistrictSuggestionModel
            spacing: 2
            delegate: RowLayout {
                id: suggestionDelegate
                objectName: "travelDistrictSuggestionDelegate"
                required property int index
                required property var model
                width: ListView.view.width
                    - (suggestionScrollBar.visible ? suggestionScrollBar.width + 4 : 0)
                spacing: 6

                StyledCheckBox {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 180
                    Layout.preferredWidth: 240
                    text: suggestionDelegate.model.label
                    checked: suggestionDelegate.model.selected
                    onToggled: root.host.travelDistrictSuggestionModel.setRoleData(
                        suggestionDelegate.index, "selected", checked
                    )
                }
                Label {
                    objectName: "travelDistrictSuggestionStraightDistance"
                    Layout.minimumWidth: 58
                    Layout.preferredWidth: 72
                    text: suggestionDelegate.model.straightDistanceText
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
                Label {
                    Layout.minimumWidth: 58
                    Layout.preferredWidth: 72
                    text: suggestionDelegate.model.straightDurationText
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
                Label {
                    Layout.minimumWidth: 58
                    Layout.preferredWidth: 82
                    text: suggestionDelegate.model.roadDistanceText
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
                Label {
                    Layout.minimumWidth: 58
                    Layout.preferredWidth: 82
                    text: suggestionDelegate.model.roadDurationText
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
            ScrollBar.vertical: StyledScrollBar {
                id: suggestionScrollBar
                objectName: "travelDistrictSuggestionScrollBar"
                policy: ScrollBar.AsNeeded
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Item { Layout.fillWidth: true }
            StyledButton {
                objectName: "travelDistrictSuggestionDismissButton"
                variant: "secondary"
                text: "Ahora no"
                onClicked: root.host.minimizeTravelDistrictSuggestions()
            }
            StyledButton {
                objectName: "applyTravelDistrictSuggestionsButton"
                variant: "primary"
                text: "Usar distritos seleccionados"
                enabled: root.selectedDistrictCount > 0
                    && !root.errorMessage.length
                onClicked: {
                    var codes = [];
                    for (let index = 0; index < root.host.travelDistrictSuggestionModel.count; index++) {
                        let item = root.host.travelDistrictSuggestionModel.get(index);
                        if (item.selected)
                            codes.push(item.code);
                    }
                    root.applyRequested(codes);
                }
            }
        }
    }
}
