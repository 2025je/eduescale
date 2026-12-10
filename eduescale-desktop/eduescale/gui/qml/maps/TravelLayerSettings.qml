pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

// Ajustes de viaje que se muestran como propiedades de las capas «origin» y «reach».
ColumnLayout {
    id: settings
    required property var map
    required property var mapView
    required property string kind
    readonly property var controller: map.travelController
    readonly property bool isOrigin: kind === "origin"
    spacing: 8

    component Hint: Label {
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        color: EduStyle.Style.mutedTextColor
    }

    Hint {
        visible: settings.map.schoolMode
        text: "Se consideran solo los colegios de esta búsqueda."
    }

    // -- Capa de origen ----------------------------------------------------

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 8

        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: settings.map.travelHasOrigin
                ? "Origen: " + (settings.map.travelOriginDistrict || "distrito no identificado") + "."
                    + (settings.map.travelOriginCriterion ? "\n" + settings.map.travelOriginCriterion : "")
                : "Elige un distrito: se usará su Plaza de Armas como punto de partida; "
                    + "si no tiene una registrada, su localidad o un punto interior."
        }
        StyledButton {
            objectName: "pickTravelDistrictButton"
            Layout.fillWidth: true
            text: "Elegir distrito"
            onClicked: {
                settings.map.waitingForTravelOrigin = true
                settings.map.travelError = "Haz clic dentro de un distrito."
                settings.mapView.runJavaScript("window.pickTravelOrigin('district')")
            }
        }
    }

    // -- Capa de áreas alcanzables ----------------------------------------

    ColumnLayout {
        Layout.fillWidth: true
        visible: !settings.isOrigin
        spacing: 8

        Label { text: "Tiempo máximo (minutos)" }
        SpinBox {
            id: travelMinutes
            objectName: "travelMinutes"
            from: 1
            to: 1440
            editable: true
            value: settings.map.travelMinutes.value
            property bool ready: false
            Component.onCompleted: ready = true
            onValueChanged: if (ready) settings.map.travelMinutes.value = value
        }
        Label { text: "Áreas que se mostrarán" }
        StyledCheckBox {
            objectName: "travelStraightCheckBox"
            text: "Línea recta (rojo)"
            checked: settings.map.travelStraightCheckBox.checked
            onClicked: {
                settings.map.travelStraightCheckBox.checked = checked
                settings.map.changeTravelAreas()
                settings.map.scheduleStateSave()
            }
        }
        StyledCheckBox {
            id: travelRoadCheckBox
            objectName: "travelRoadCheckBox"
            text: "Por carretera (azul)"
            checked: settings.map.travelRoadCheckBox.checked
            onClicked: {
                settings.map.travelRoadCheckBox.checked = checked
                settings.map.changeTravelAreas()
                settings.map.scheduleStateSave()
            }
        }
        StyledCheckBox {
            objectName: "travelBandsCheckBox"
            text: "Mostrar zonas de tiempo y radio"
            enabled: travelRoadCheckBox.checked
            checked: settings.map.travelBandsCheckBox.checked
            onClicked: {
                settings.map.travelBandsCheckBox.checked = checked
                settings.map.scheduleTravel()
                settings.map.scheduleStateSave()
            }
        }
        Label { text: "Medio de transporte" }
        StyledComboBox {
            objectName: "travelTransport"
            Layout.fillWidth: true
            model: ["Automóvil", "A pie"]
            currentIndex: settings.map.travelTransport.currentIndex
            property bool ready: false
            Component.onCompleted: ready = true
            onCurrentIndexChanged: if (ready) settings.map.travelTransport.currentIndex = currentIndex
        }
        Label {
            visible: settings.map.travelStraightCheckBox.checked
            text: "Velocidad estimada (km/h)"
        }
        SpinBox {
            objectName: "travelSpeed"
            visible: settings.map.travelStraightCheckBox.checked
            from: 1
            to: 200
            editable: true
            value: settings.map.travelSpeed.value
            property bool ready: false
            Component.onCompleted: ready = true
            onValueChanged: if (ready) settings.map.travelSpeed.value = value
        }
        Hint {
            text: "La línea recta no sigue calles ni obstáculos. El círculo morado marca la distancia al punto más lejano del área por carretera; en la vista por zonas se muestra en su lugar el radio configurado. El área por carretera es aproximada, hasta 120 minutos, sin tráfico en tiempo real ni accesos a la red vial."
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: travelRoadCheckBox.checked && settings.controller
                && !settings.controller.roadGraph.supported
            text: "El área por carretera requiere Python 3.12 o superior."
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: travelRoadCheckBox.checked && settings.controller
                && settings.controller.roadGraph.supported
                && !settings.controller.roadGraph.available
            text: "Descarga la red vial para mostrar el área por carretera."
        }
        Label {
            objectName: "travelRoadTimeWarning"
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: travelRoadCheckBox.checked && settings.controller
                && travelMinutes.value > settings.controller.maxRoadAreaMinutes
            text: settings.controller
                ? "El área por carretera admite como máximo "
                    + settings.controller.maxRoadAreaMinutes + " minutos."
                : ""
        }
        StyledButton {
            objectName: "downloadRoadGraphButton"
            Layout.fillWidth: true
            visible: travelRoadCheckBox.checked && settings.controller
                && settings.controller.roadGraph.supported
                && !settings.controller.roadGraph.available
            enabled: settings.controller != null && !settings.controller.roadGraph.busy
            text: settings.controller && settings.controller.roadGraph.busy
                ? "Descargando red vial..." : "Descargar red vial de Perú (~425 MiB)"
            onClicked: settings.controller.roadGraph.download()
        }
        ProgressBar {
            Layout.fillWidth: true
            visible: settings.controller && settings.controller.roadGraph.busy
            value: settings.controller ? settings.controller.roadGraph.progress : 0
            indeterminate: !settings.controller || !settings.controller.roadGraph.progressKnown
        }
        Label {
            objectName: "roadGraphDownloadProgress"
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: settings.controller && settings.controller.roadGraph.busy
            text: settings.controller ? settings.controller.roadGraph.progressText : ""
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: settings.controller && settings.controller.roadGraph.error.length > 0
            text: settings.controller ? settings.controller.roadGraph.error : ""
            color: EduStyle.Style.dangerColor
        }
        StyledProgressBar {
            objectName: "travelProgress"
            Layout.fillWidth: true
            visible: settings.controller && settings.controller.busy
            indeterminate: true
            Accessible.name: "Progreso del cálculo del área de alcance"
        }
        Label {
            objectName: "travelTimingDiagnostics"
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            visible: settings.controller && settings.controller.hasArea
                && settings.controller.timings.preparation !== undefined
            text: {
                if (!visible)
                    return ""
                var t = settings.controller.timings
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
            visible: settings.map.autoSuggestTravelDistricts
                && settings.controller && settings.controller.hasArea
            enabled: settings.controller && !settings.controller.busy
                && !settings.map.findingTravelDistricts
            text: settings.map.findingTravelDistricts
                ? "Identificando distritos..." : "Elegir distritos dentro del área"
            onClicked: settings.map.requestTravelDistrictSuggestions()
        }
        StyledButton {
            Layout.fillWidth: true
            visible: settings.controller && settings.controller.hasArea
            text: "Quitar área de alcance"
            onClicked: settings.map.invalidateTravel()
        }
    }

    Label {
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        text: settings.map.travelError.length ? settings.map.travelError
            : settings.controller ? settings.controller.status : ""
    }
}
