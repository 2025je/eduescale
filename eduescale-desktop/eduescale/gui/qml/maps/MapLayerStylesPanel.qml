pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

ColumnLayout {
    id: panel
    required property var layerStyles
    required property var map
    readonly property var swatches: [
        "#176B50", "#1766D1", "#D14333", "#D97706", "#7B3FB2", "#102A43", "#7E9188"
    ]
    readonly property var visitOptions: [
        {value: "", text: "Sin marcar"},
        {value: "visitado", text: "Visitado"},
        {value: "pendiente", text: "Pendiente"},
        {value: "observaciones", text: "Con observaciones"}
    ]
    property bool expanded: false
    readonly property var bandSwatches: [
        "#1A9850", "#B6DB6C", "#FDAE61", "#D7191C", "#1766D1", "#7B3FB2"
    ]
    property string only: ""
    function shows(key) { return only === "" || only === key }
    objectName: "mapLayerStylesPanel"
    visible: layerStyles.available
    spacing: 6

    component SectionLabel: Label {
        visible: panel.only === ""
        Layout.topMargin: 4
        font.bold: true
        color: EduStyle.Style.mutedTextColor
    }

    component ColorRow: RowLayout {
        id: colorRow
        required property string caption
        required property string group
        required property string key
        property var swatchColors: panel.swatches
        Layout.fillWidth: true
        spacing: 4

        Label {
            text: colorRow.caption
            color: EduStyle.Style.textColor
            Layout.preferredWidth: 72
            elide: Text.ElideRight
        }

        Repeater {
            model: colorRow.swatchColors

            Rectangle {
                id: swatch
                required property string modelData
                readonly property bool current:
                    panel.layerStyles.styles[colorRow.group][colorRow.key] === modelData
                implicitWidth: 20
                implicitHeight: 20
                radius: 10
                color: modelData
                border.width: current ? 3 : 1
                border.color: current ? EduStyle.Style.textColor : EduStyle.Style.borderColor
                Accessible.role: Accessible.Button
                Accessible.name: colorRow.caption + " " + modelData

                MouseArea {
                    anchors.fill: parent
                    onClicked: panel.layerStyles.setStyle(
                        colorRow.group, colorRow.key, swatch.modelData)
                }
            }
        }

        Button {
            text: "Más…"
            Accessible.name: colorRow.caption + ": elegir otro color"
            onClicked: {
                colorDialog.selectedColor = panel.layerStyles.styles[colorRow.group][colorRow.key]
                colorDialog.open()
            }
        }

        ColorDialog {
            id: colorDialog
            title: colorRow.caption
            onAccepted: panel.layerStyles.setStyle(
                colorRow.group, colorRow.key, selectedColor.toString().toUpperCase())
        }
    }

    component SliderRow: RowLayout {
        id: sliderRow
        required property string caption
        required property string group
        required property string key
        property alias from: slider.from
        property alias to: slider.to
        property alias stepSize: slider.stepSize
        Layout.fillWidth: true
        spacing: 4

        Label {
            text: sliderRow.caption
            color: EduStyle.Style.textColor
            Layout.preferredWidth: 72
            elide: Text.ElideRight
        }

        Slider {
            id: slider
            Layout.fillWidth: true
            value: panel.layerStyles.styles[sliderRow.group][sliderRow.key]
            Accessible.name: sliderRow.caption
            onMoved: panel.layerStyles.setStyle(sliderRow.group, sliderRow.key, value)
        }
    }

    ColumnLayout {
        Layout.fillWidth: true
        visible: panel.expanded
        spacing: 6

        ColumnLayout {
            Layout.fillWidth: true
            visible: panel.shows("basemap")
            spacing: 6

        SectionLabel { text: "Mapa base" }
        MapStyleSelector {
            map: panel.map
            webView: panel.map.webView
        }

        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: panel.shows("schools")
            spacing: 6

        SectionLabel { text: "Colegios" }
        SliderRow {
            caption: "Tamaño"
            group: "schools"
            key: "size"
            from: 0.5
            to: 3
            stepSize: 0.1
        }
        StyledCheckBox {
            Layout.fillWidth: true
            text: "Color por estado de gestión"
            checked: panel.layerStyles.styles.schools.colorMode === "gestion"
            Accessible.name: text
            onToggled: panel.layerStyles.setStyle(
                "schools", "colorMode", checked ? "gestion" : "uniform")
        }
        StyledCheckBox {
            Layout.fillWidth: true
            text: "Color por nivel educativo"
            checked: panel.layerStyles.styles.schools.colorMode === "nivel"
            Accessible.name: text
            onToggled: panel.layerStyles.setStyle(
                "schools", "colorMode", checked ? "nivel" : "uniform")
        }
        ColorRow {
            visible: panel.layerStyles.styles.schools.colorMode === "uniform"
            caption: "Color"
            group: "schools"
            key: "color"
        }
        StyledCheckBox {
            Layout.fillWidth: true
            text: "Mostrar nombres"
            checked: panel.layerStyles.styles.schools.labels
            Accessible.name: text
            onToggled: panel.layerStyles.setStyle("schools", "labels", checked)
        }
        StyledCheckBox {
            objectName: panel.map.schoolMode
                ? "liveSchoolClusterCheckBox" : "selectionSchoolClusterCheckBox"
            Layout.fillWidth: true
            visible: panel.map.schoolMode || panel.map.schoolOverlayControl
            checked: panel.map.schoolClusterCheckBox.checked
            enabled: panel.map.mapReady && panel.map.schoolLocationsVisible
            text: "Agrupar colegios"
            Accessible.name: text
            onToggled: panel.map.schoolClusterCheckBox.checked = checked
        }
        RowLayout {
            Layout.fillWidth: true
            visible: panel.map.schoolOverlayControl && !!panel.map.stateStore
            spacing: 4

            Label {
                text: "Máx. visibles"
                color: EduStyle.Style.textColor
                Layout.preferredWidth: 84
                elide: Text.ElideRight
            }

            SpinBox {
                objectName: "visibleSchoolLimitSpinBox"
                Layout.fillWidth: true
                from: panel.map.stateStore ? panel.map.stateStore.minVisibleSchoolLimit : 1000
                to: panel.map.stateStore ? panel.map.stateStore.maxVisibleSchoolLimit : 50000
                stepSize: 1000
                editable: true
                value: panel.map.stateStore ? panel.map.stateStore.visibleSchoolLimit : 10000
                Accessible.name: "Máximo de colegios visibles en el mapa"
                ToolTip.visible: hovered
                ToolTip.text: "Si la vista supera este número, se ocultan los colegios. Un valor alto puede ralentizar el mapa."
                onValueModified: panel.map.stateStore.setVisibleSchoolLimit(value)
            }
        }

        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: panel.shows("districts")
            spacing: 6

        SectionLabel { text: "Distritos" }
        ColorRow { caption: "Contorno"; group: "districts"; key: "outlineColor" }
        SliderRow {
            caption: "Grosor"
            group: "districts"
            key: "outlineWidth"
            from: 0.25
            to: 4
            stepSize: 0.25
        }

        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: panel.shows("selectedDistricts")
            spacing: 6

        SectionLabel { text: "Distritos seleccionados" }
        ColorRow { caption: "Relleno"; group: "selectedDistricts"; key: "fillColor" }
        SliderRow {
            caption: "Opacidad"
            group: "selectedDistricts"
            key: "fillOpacity"
            from: 0
            to: 1
            stepSize: 0.05
        }
        ColorRow { caption: "Contorno"; group: "selectedDistricts"; key: "outlineColor" }
        SliderRow {
            caption: "Grosor"
            group: "selectedDistricts"
            key: "outlineWidth"
            from: 0.25
            stepSize: 0.25
        }

        Label {
            text: "Distritos en la capa (" + panel.map.selectedCodes.length + ")"
            font.bold: true
            color: EduStyle.Style.textColor
            Layout.topMargin: 6
        }
        Label {
            visible: panel.map.selectedCodes.length === 0
            text: "Ninguno. Búscalos abajo o haz clic en el mapa."
            color: EduStyle.Style.mutedTextColor
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
        ListView {
            id: selectedDistrictList
            objectName: "selectedDistrictList"
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(count, 6) * 30
            visible: count > 0
            clip: true
            model: panel.map.selectedCodes
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AlwaysOn }
            delegate: RowLayout {
                id: districtRow
                required property string modelData
                width: ListView.view.width - 14
                height: 30
                Label {
                    text: panel.map.districtName(districtRow.modelData)
                    color: EduStyle.Style.textColor
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
                StyledButton {
                    objectName: "removeSelectedDistrictButton"
                    variant: "quiet"
                    iconName: "delete"
                    text: ""
                    implicitHeight: 28
                    implicitWidth: 30
                    ToolTip.visible: hovered
                    ToolTip.text: "Quitar de la selección"
                    Accessible.name: "Quitar distrito de la selección"
                    onClicked: panel.map.removeSelectedDistrict(districtRow.modelData)
                }
            }
        }

        StyledTextField {
            id: districtAddField
            objectName: "selectedDistrictSearchField"
            property var results: []
            Layout.fillWidth: true
            placeholderText: "Añadir distrito (nombre)"
            Accessible.name: "Buscar distrito para añadir"
            function normalized(value) {
                return String(value).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
            }
            onTextChanged: {
                const query = normalized(text.trim())
                const found = []
                if (query.length >= 2) {
                    const codes = panel.map.districtCodes
                    for (let index = 0; index < codes.length && found.length < 6; ++index) {
                        const code = String(codes[index])
                        if (panel.map.selectedCodes.indexOf(code) >= 0)
                            continue
                        const label = panel.map.districtName(code)
                        if (normalized(label).indexOf(query) >= 0)
                            found.push({code: code, label: label})
                    }
                }
                results = found
            }
        }
        Repeater {
            model: districtAddField.results
            StyledButton {
                id: addResult
                required property var modelData
                objectName: "addSelectedDistrictButton"
                Layout.fillWidth: true
                variant: "secondary"
                text: "+ " + addResult.modelData.label
                onClicked: {
                    panel.map.addSelectedDistrict(addResult.modelData.code)
                    districtAddField.text = ""
                }
            }
        }

        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: panel.shows("routes")
            spacing: 6

        SectionLabel { text: "Rutas" }
        ColorRow { caption: "Color"; group: "routes"; key: "color" }
        SliderRow {
            caption: "Grosor"
            group: "routes"
            key: "width"
            from: 1
            to: 12
            stepSize: 1
        }
        Label {
            text: "Trazado"
            color: EduStyle.Style.textColor
        }
        ComboBox {
            id: routePath
            objectName: "routePathCombo"
            Layout.fillWidth: true
            textRole: "text"
            valueRole: "value"
            model: [
                {text: "Automático (carretera si hay)", value: "auto"},
                {text: "Solo carretera", value: "road"},
                {text: "Línea recta", value: "straight"}
            ]
            currentIndex: Math.max(0, indexOfValue(panel.layerStyles.styles.routes.path))
            Accessible.name: "Trazado de la ruta"
            onActivated: panel.layerStyles.setStyle("routes", "path", currentValue)
        }
        StyledCheckBox {
            Layout.fillWidth: true
            text: "Distancia y tiempo estimado"
            checked: panel.layerStyles.styles.routes.showLabel
            Accessible.name: text
            onToggled: panel.layerStyles.setStyle("routes", "showLabel", checked)
        }

        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: panel.shows("roads")
            spacing: 6

        SectionLabel { text: "Carreteras" }
        ColorRow { caption: "Principales"; group: "roads"; key: "majorColor" }
        SliderRow {
            caption: "Grosor"
            group: "roads"
            key: "majorWidth"
            from: 0.5
            to: 4
            stepSize: 0.1
        }
        ColorRow { caption: "Secundarias"; group: "roads"; key: "secondaryColor" }
        SliderRow {
            caption: "Grosor"
            group: "roads"
            key: "secondaryWidth"
            from: 0.5
            to: 4
            stepSize: 0.1
        }
        ColorRow { caption: "Locales"; group: "roads"; key: "minorColor" }
        SliderRow {
            caption: "Grosor"
            group: "roads"
            key: "minorWidth"
            from: 0.5
            to: 4
            stepSize: 0.1
        }

        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: panel.shows("reach")
            spacing: 6

        SectionLabel {
            text: "Áreas alcanzables"
            visible: panel.map.travelEnabled
        }
        ColorRow {
            visible: panel.map.travelEnabled
            caption: "Color"
            group: "reach"
            key: "color"
        }
        SliderRow {
            visible: panel.map.travelEnabled
            caption: "Opacidad"
            group: "reach"
            key: "opacity"
            from: 0
            to: 1
            stepSize: 0.05
        }
        RowLayout {
            Layout.fillWidth: true
            visible: panel.map.travelEnabled
            spacing: 4

            Label {
                text: "Tiempo límite"
                color: EduStyle.Style.textColor
                Layout.preferredWidth: 72
                elide: Text.ElideRight
            }

            SpinBox {
                objectName: "reachTimeLimitSpinBox"
                Layout.fillWidth: true
                from: 1
                to: 1440
                editable: true
                value: panel.map.travelMinutes.value
                textFromValue: function(value) { return value + " min" }
                valueFromText: function(text) { return parseInt(text) }
                Accessible.name: "Tiempo límite en minutos"
                onValueModified: panel.map.travelMinutes.value = value
            }
        }
        SectionLabel { text: "Zonas por carretera" }
        ColorRow {
            visible: panel.map.travelEnabled
            caption: "Zona 1"; group: "reach"; key: "band1"; swatchColors: panel.bandSwatches
        }
        ColorRow {
            visible: panel.map.travelEnabled
            caption: "Zona 2"; group: "reach"; key: "band2"; swatchColors: panel.bandSwatches
        }
        ColorRow {
            visible: panel.map.travelEnabled
            caption: "Zona 3"; group: "reach"; key: "band3"; swatchColors: panel.bandSwatches
        }
        ColorRow {
            visible: panel.map.travelEnabled
            caption: "Zona 4"; group: "reach"; key: "band4"; swatchColors: panel.bandSwatches
        }
        RowLayout {
            Layout.fillWidth: true
            visible: panel.map.travelEnabled
            spacing: 4

            Label {
                text: "Radio"
                color: EduStyle.Style.textColor
                Layout.preferredWidth: 72
            }

            SpinBox {
                objectName: "reachRadiusSpinBox"
                Layout.fillWidth: true
                from: 1
                to: 100
                editable: true
                value: Math.round(panel.layerStyles.styles.reach.radiusKm)
                textFromValue: function(value) { return value + " km" }
                valueFromText: function(text) { return parseInt(text) }
                Accessible.name: "Radio en kilómetros"
                onValueModified: panel.layerStyles.setStyle("reach", "radiusKm", value)
            }
        }

        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: panel.shows("origin")
            spacing: 6

        SectionLabel { text: "Origen (Plaza de Armas)" }
        ColorRow { caption: "Color"; group: "origin"; key: "color" }
        SliderRow {
            caption: "Tamaño"
            group: "origin"
            key: "size"
            from: 3
            to: 24
            stepSize: 1
        }
        SliderRow {
            caption: "Opacidad"
            group: "origin"
            key: "opacity"
            from: 0
            to: 1
            stepSize: 0.05
        }

        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: panel.shows("visits")
            spacing: 6

        SectionLabel { text: "Visitas" }
        StyledCheckBox {
            Layout.fillWidth: true
            text: "Mostrar símbolos de visita"
            checked: panel.layerStyles.styles.visits.visible
            Accessible.name: text
            onToggled: panel.layerStyles.setStyle("visits", "visible", checked)
        }
        Label {
            Layout.fillWidth: true
            text: panel.layerStyles.selectedSchoolId
                ? "Colegio seleccionado" : "Selecciona un colegio para marcar su visita."
            wrapMode: Text.WordWrap
            color: EduStyle.Style.textColor
        }
        ComboBox {
            objectName: "schoolVisitComboBox"
            Layout.fillWidth: true
            visible: panel.layerStyles.selectedSchoolId !== ""
            model: panel.visitOptions
            textRole: "text"
            valueRole: "value"
            currentIndex: Math.max(0, indexOfValue(panel.layerStyles.selectedVisitStatus))
            Accessible.name: "Estado de visita del colegio"
            onActivated: panel.layerStyles.setVisit(
                panel.layerStyles.selectedSchoolId, currentValue)
        }

        }

        StyledButton {
            Layout.fillWidth: true
            text: "Restablecer estilos"
            Accessible.name: text
            onClicked: panel.layerStyles.resetStyles()
        }
    }
}
