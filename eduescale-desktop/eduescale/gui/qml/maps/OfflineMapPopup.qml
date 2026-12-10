import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

// Descarga del mapa base offline de Perú.
Popup {
    id: popup
    required property var map
    readonly property var controller: popup.map.basemapController

    objectName: popup.map.schoolMode ? "liveOfflineMapPopup" : "selectionOfflineMapPopup"
    padding: 12
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    background: Rectangle {
        radius: EduStyle.Style.cardRadius
        color: EduStyle.Style.surfaceColor
        border.color: EduStyle.Style.borderColor
    }
    contentItem: ColumnLayout {
        spacing: 8
        Label {
            text: "Mapa offline de Perú"
            font.bold: true
            Layout.fillWidth: true
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: "Descarga el mapa base de Perú (Protomaps / OpenStreetMap) en un solo archivo para usarlo sin internet. Aparecerán los estilos «Offline». OSM, Liberty, Topográfico y Satélite siguen requiriendo conexión."
        }
        RowLayout {
            Layout.fillWidth: true
            visible: popup.controller !== null && !popup.controller.busy
            Label {
                text: "Zoom máximo"
                Layout.fillWidth: true
            }
            SpinBox {
                id: offlineMaxZoom
                objectName: "offlineMapMaxZoomSpinBox"
                from: popup.controller ? popup.controller.minMaxZoom : 4
                to: popup.controller ? popup.controller.maxMaxZoom : 14
                value: popup.controller ? popup.controller.defaultMaxZoom : 10
                editable: true
            }
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: popup.controller !== null && !popup.controller.busy
            text: "Tamaño aproximado: zoom 8 ≈ 5 MB, 10 ≈ 25 MB, 12 ≈ 110 MB, 14 ≈ 450 MB. Por encima del zoom elegido el mapa solo se amplía."
        }
        StyledButton {
            objectName: "downloadOfflineMapButton"
            Layout.fillWidth: true
            visible: popup.controller !== null
            enabled: popup.controller !== null && !popup.controller.busy
            text: popup.controller && popup.controller.busy
                ? "Descargando mapa..."
                : popup.controller && popup.controller.available
                    ? "Descargar de nuevo con este zoom" : "Descargar mapa de Perú"
            onClicked: popup.controller.download(offlineMaxZoom.value)
        }
        StyledButton {
            objectName: "cancelOfflineMapDownloadButton"
            Layout.fillWidth: true
            visible: popup.controller !== null && popup.controller.busy
            text: "Cancelar descarga"
            onClicked: popup.controller.cancel()
        }
        ProgressBar {
            Layout.fillWidth: true
            visible: popup.controller !== null && popup.controller.busy
            indeterminate: popup.controller !== null && popup.controller.indeterminate
            value: popup.controller ? popup.controller.progress : 0
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: popup.controller !== null && popup.controller.error.length > 0
            text: popup.controller ? popup.controller.error : ""
            color: EduStyle.Style.dangerColor
        }
    }
}
