pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

Popup {
    id: travelPopup
    required property var map
    required property var mapView
    required property var surface
    required property var controls
    required property var toggle
    required property var recalculateTimer
    required property Component legendComponent
    property alias minutesControl: travelMinutes
    property alias straightControl: travelStraightCheckBox
    property alias roadControl: travelRoadCheckBox
    property alias bandsControl: travelBandsCheckBox
    property alias transportControl: travelTransport
    property alias speedControl: travelSpeed
    objectName: "travelTimePopup"
    x: surface.width >= controls.width + 12 + 8 + width + 12
        ? controls.x + controls.width + 8 : 12
    y: toggle.y + toggle.height + 8
    width: Math.min(380, surface.width - 24)
    height: Math.min(520, surface.height - y - 8)
    padding: 10
    clip: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    background: Rectangle {
        radius: EduStyle.Style.cardRadius
        color: EduStyle.Style.surfaceColor
        border.color: EduStyle.Style.borderColor
    }
    contentItem: ScrollView {
        id: travelScroll
        clip: true
        contentWidth: availableWidth
        ColumnLayout {
            width: parent.width
            spacing: 8
                Label {
                    text: "Área de alcance por tiempo"
                    font.bold: true
                    Layout.fillWidth: true
                }
                Label {
                    visible: travelPopup.map.schoolMode
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: "Se consideran solo los colegios de esta búsqueda."
                }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: travelPopup.map.travelHasOrigin
                        ? "Origen: "
                            + (travelPopup.map.travelOriginDistrict
                                ? travelPopup.map.travelOriginDistrict + " · " : "")
                            + travelPopup.map.travelLatitude.toFixed(5) + ", "
                            + travelPopup.map.travelLongitude.toFixed(5) + ". Arrastra el marcador para moverlo."
                        : "Selecciona un distrito o elige un punto de partida."
                }
                RowLayout {
                    Layout.fillWidth: true
                    StyledButton {
                        objectName: "pickTravelPointButton"
                        Layout.fillWidth: true
                        text: "Elegir punto"
                        onClicked: {
                            travelPopup.map.waitingForTravelOrigin = true
                            travelPopup.mapView.runJavaScript("window.pickTravelOrigin('point')")
                            travelPopup.close()
                        }
                    }
                    StyledButton {
                        objectName: "pickTravelDistrictButton"
                        Layout.fillWidth: true
                        text: "Elegir distrito"
                        onClicked: {
                            travelPopup.map.waitingForTravelOrigin = true
                            travelPopup.map.travelError = "Haz clic dentro de un distrito."
                            travelPopup.mapView.runJavaScript("window.pickTravelOrigin('district')")
                            travelPopup.close()
                        }
                    }
                }
                Label { text: "Tiempo máximo (minutos)" }
                SpinBox {
                    id: travelMinutes
                    objectName: "travelMinutes"
                    from: 1
                    to: 1440
                    value: 60
                    editable: true
                    onValueChanged: {
                        travelPopup.map.scheduleTravel()
                        travelPopup.map.scheduleStateSave()
                    }
                }
                Label { text: "Áreas que se mostrarán" }
                StyledCheckBox {
                    id: travelStraightCheckBox
                    objectName: "travelStraightCheckBox"
                    text: "Línea recta (rojo)"
                    checked: true
                    onClicked: {
                        travelPopup.map.changeTravelAreas()
                        travelPopup.map.scheduleStateSave()
                    }
                }
                StyledCheckBox {
                    id: travelRoadCheckBox
                    objectName: "travelRoadCheckBox"
                    text: "Por carretera (azul)"
                    checked: true
                    onClicked: {
                        travelPopup.map.changeTravelAreas()
                        travelPopup.map.scheduleStateSave()
                    }
                }
                StyledCheckBox {
                    id: travelBandsCheckBox
                    objectName: "travelBandsCheckBox"
                    text: "Mostrar zonas de tiempo y radio de 5 km"
                    enabled: travelRoadCheckBox.checked
                    checked: false
                    onClicked: {
                        travelPopup.map.scheduleTravel()
                        travelPopup.map.scheduleStateSave()
                        if (checked) {
                            Qt.callLater(function() {
                                if (!travelBandsCheckBox.checked || !travelPopup.visible)
                                    return
                                let flickable = travelScroll.contentItem
                                if (flickable.contentHeight > flickable.height)
                                    flickable.contentY = Math.min(
                                        flickable.contentHeight - flickable.height,
                                        Math.max(0, popupLegend.y + popupLegend.height - flickable.height))
                            })
                        }
                    }
                }
                Loader {
                    id: popupLegend
                    objectName: "travelBandsPopupLegend"
                    visible: travelRoadCheckBox.checked && travelBandsCheckBox.checked
                    Layout.fillWidth: true
                    active: visible
                    sourceComponent: travelPopup.legendComponent
                }
                Label { text: "Medio de transporte" }
                StyledComboBox {
                    id: travelTransport
                    objectName: "travelTransport"
                    Layout.fillWidth: true
                    model: ["Automóvil", "A pie"]
                    onCurrentIndexChanged: {
                        travelSpeed.value = currentIndex === 0 ? 40 : 5
                        travelPopup.map.scheduleTravel()
                        travelPopup.map.scheduleSelectedSchoolTravel()
                        travelPopup.map.scheduleStateSave()
                    }
                }
                Label {
                    visible: travelStraightCheckBox.checked
                    text: "Velocidad estimada (km/h)"
                }
                SpinBox {
                    id: travelSpeed
                    objectName: "travelSpeed"
                    visible: travelStraightCheckBox.checked
                    from: 1
                    to: 200
                    value: 40
                    editable: true
                    onValueChanged: {
                        travelPopup.map.scheduleTravel()
                        travelPopup.map.scheduleSelectedSchoolTravel()
                        travelPopup.map.scheduleStateSave()
                    }
                }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: "La línea recta no sigue calles ni obstáculos. El círculo morado marca la distancia al punto más lejano del área por carretera; en la vista por zonas se muestra en su lugar un radio de 5 km. El área por carretera es aproximada, hasta 120 minutos, sin tráfico en tiempo real ni accesos a la red vial."
                }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    visible: travelRoadCheckBox.checked && travelPopup.map.travelController
                        && !travelPopup.map.travelController.roadGraph.supported
                    text: "El área por carretera requiere Python 3.12 o superior."
                }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    visible: travelRoadCheckBox.checked && travelPopup.map.travelController
                        && travelPopup.map.travelController.roadGraph.supported
                        && !travelPopup.map.travelController.roadGraph.available
                    text: "Descarga la red vial para mostrar el área por carretera."
                }
                Label {
                    objectName: "travelRoadTimeWarning"
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    visible: travelRoadCheckBox.checked && travelPopup.map.travelController
                        && travelMinutes.value > travelPopup.map.travelController.maxRoadAreaMinutes
                    text: travelPopup.map.travelController
                        ? "El área por carretera admite como máximo "
                            + travelPopup.map.travelController.maxRoadAreaMinutes + " minutos."
                        : ""
                }
                StyledButton {
                    objectName: "downloadRoadGraphButton"
                    Layout.fillWidth: true
                    visible: travelRoadCheckBox.checked && travelPopup.map.travelController
                        && travelPopup.map.travelController.roadGraph.supported
                        && !travelPopup.map.travelController.roadGraph.available
                    enabled: travelPopup.map.travelController != null
                        && !travelPopup.map.travelController.roadGraph.busy
                    text: travelPopup.map.travelController && travelPopup.map.travelController.roadGraph.busy
                        ? "Descargando red vial..." : "Descargar red vial de Perú (~425 MiB)"
                    onClicked: travelPopup.map.travelController.roadGraph.download()
                }
                ProgressBar {
                    Layout.fillWidth: true
                    visible: travelPopup.map.travelController && travelPopup.map.travelController.roadGraph.busy
                    value: travelPopup.map.travelController ? travelPopup.map.travelController.roadGraph.progress : 0
                    indeterminate: !travelPopup.map.travelController
                        || !travelPopup.map.travelController.roadGraph.progressKnown
                }
                Label {
                    objectName: "roadGraphDownloadProgress"
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    visible: travelPopup.map.travelController && travelPopup.map.travelController.roadGraph.busy
                    text: travelPopup.map.travelController ? travelPopup.map.travelController.roadGraph.progressText : ""
                }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    visible: travelPopup.map.travelController && travelPopup.map.travelController.roadGraph.error.length > 0
                    text: travelPopup.map.travelController ? travelPopup.map.travelController.roadGraph.error : ""
                    color: EduStyle.Style.dangerColor
                }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: travelPopup.map.travelError.length ? travelPopup.map.travelError
                        : travelPopup.map.travelController ? travelPopup.map.travelController.status : ""
                }
                StyledProgressBar {
                    objectName: "travelProgress"
                    Layout.fillWidth: true
                    visible: travelPopup.map.travelController && travelPopup.map.travelController.busy
                    indeterminate: true
                    Accessible.name: "Progreso del cálculo del área de alcance"
                }
                Label {
                    objectName: "travelTimingDiagnostics"
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    visible: travelPopup.map.travelController && travelPopup.map.travelController.hasArea
                        && travelPopup.map.travelController.timings.preparation !== undefined
                    text: {
                        if (!visible)
                            return ""
                        var t = travelPopup.map.travelController.timings
                        var drawing = t.renderError !== undefined
                            ? "No disponible: " + t.renderError
                            : t.rendering !== undefined
                                ? t.rendering.toFixed(2) + " s"
                                : "Pendiente"
                        return "Diagnóstico: espera " + t.queue.toFixed(2)
                            + " s · preparación del motor " + t.preparation.toFixed(2)
                            + " s · cálculo del área " + t.calculation.toFixed(2)
                            + " s · serialización " + t.serialization.toFixed(2)
                            + " s · dibujo " + drawing
                            + ". La lectura de la red también puede ocurrir durante el cálculo."
                    }
                }
                StyledButton {
                    objectName: "suggestTravelDistrictsButton"
                    Layout.fillWidth: true
                    visible: travelPopup.map.autoSuggestTravelDistricts
                        && travelPopup.map.travelController && travelPopup.map.travelController.hasArea
                    enabled: travelPopup.map.travelController
                        && !travelPopup.map.travelController.busy
                        && !travelPopup.map.findingTravelDistricts
                    text: travelPopup.map.findingTravelDistricts
                        ? "Identificando distritos..." : "Elegir distritos dentro del área"
                    onClicked: travelPopup.map.requestTravelDistrictSuggestions()
                }
                StyledButton {
                    Layout.fillWidth: true
                    visible: travelPopup.map.travelController && (travelPopup.map.travelController.hasArea
                        || travelPopup.recalculateTimer.running)
                    text: "Quitar área de alcance"
                    onClicked: travelPopup.map.invalidateTravel()
                }
        }
    }
}

