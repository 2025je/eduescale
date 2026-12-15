import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

StyledDialog {
    id: root
    objectName: "exportConfirmationDialog"

    property string description: ""
    property string searchSummary: ""
    property string destinationName: ""
    property string continueLabel: "Continuar"
    property bool showGoogleMapsOption: false
    property alias includeGoogleMaps: googleMapsCheckBox.checked
    property bool showDistanceOption: false
    property string originLabel: ""
    property bool roadAvailable: false
    readonly property string distanceMethod: distanceCombo.currentIndex === 0 ? "straight" : "road"

    signal confirmed()

    modal: true
    anchors.centerIn: parent
    width: Math.min(parent.width - 40, 560)
    standardButtons: Dialog.NoButton

    contentItem: ColumnLayout {
        spacing: 12

        Label {
            Layout.fillWidth: true
            text: root.description
            color: EduStyle.Style.textColor
            wrapMode: Text.WordWrap
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(searchSummaryLabel.implicitHeight, 180)
            visible: root.searchSummary.length > 0
            clip: true

            Label {
                id: searchSummaryLabel
                width: parent.width
                text: root.searchSummary
                color: EduStyle.Style.mutedTextColor
                wrapMode: Text.WordWrap
            }
        }

        Label {
            Layout.fillWidth: true
            visible: root.destinationName.length > 0
            text: "Archivo: " + root.destinationName
            color: EduStyle.Style.mutedTextColor
            wrapMode: Text.WordWrap
        }

        StyledCheckBox {
            id: googleMapsCheckBox
            objectName: "googleMapsCheckBox"
            Layout.fillWidth: true
            visible: root.showGoogleMapsOption
            text: "Añadir ubicación en Google Maps"
        }

        Label {
            Layout.fillWidth: true
            text: "Distrito base: " + root.originLabel
            wrapMode: Text.WordWrap
            color: EduStyle.Style.textColor
        }

        StyledComboBox {
            id: distanceCombo
            objectName: "exportDistanceMethod"
            Layout.fillWidth: true
            visible: root.showDistanceOption
            model: ["Distancia en línea recta", "Distancia por carretera"]
        }

        Label {
            Layout.fillWidth: true
            visible: root.showDistanceOption && root.distanceMethod === "road" && !root.roadAvailable
            text: "En la capa Áreas alcanzables, activa Por carretera y descarga la red vial antes de exportar."
            wrapMode: Text.WordWrap
            color: EduStyle.Style.textColor
        }

        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8

            StyledButton {
                objectName: "cancelConfirmationButton"
                text: "Cancelar"
                variant: "secondary"
                onClicked: root.close()
            }

            StyledButton {
                objectName: "confirmActionButton"
                text: root.continueLabel
                variant: "primary"
                enabled: !root.showDistanceOption || root.distanceMethod !== "road" || root.roadAvailable
                onClicked: {
                    root.confirmed()
                    root.close()
                }
            }
        }
    }

}
