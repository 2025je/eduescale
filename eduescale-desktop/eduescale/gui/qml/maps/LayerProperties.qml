pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

ColumnLayout {
    id: panel
    required property var manager
    property var layerStyles: null
    property var map: null
    readonly property var node: manager.active
    readonly property bool isLayer: node.kind === "layer"
    readonly property bool editable: isLayer && !node.locked
    readonly property var geometryRenderers: node.renderers ? node.renderers : []
    readonly property var swatches: [
        "#176B50", "#1766D1", "#D14333", "#D97706", "#7B3FB2", "#102A43", "#7E9188"
    ]
    readonly property var filterFields: node.filterFields ? node.filterFields : []
    readonly property var currentField:
        filterFields.length > 0 && filterProperty.currentIndex >= 0
            ? filterFields[filterProperty.currentIndex] : null
    readonly property var fieldValues: currentField ? currentField.values : []
    readonly property var operatorChoices: currentField && currentField.numeric === true
        ? [
            {text: "es igual a", op: "=="}, {text: "es distinto de", op: "!="},
            {text: "mayor que", op: ">"}, {text: "menor que", op: "<"},
            {text: "mayor o igual", op: ">="}, {text: "menor o igual", op: "<="}
        ]
        : [{text: "es igual a", op: "=="}, {text: "es distinto de", op: "!="}]
    objectName: "layerProperties"
    visible: !!node.id
    spacing: 6

    component SectionLabel: Label {
        Layout.topMargin: 4
        font.bold: true
        color: EduStyle.Style.mutedTextColor
    }

    component ColorRow: RowLayout {
        id: colorRow
        required property string caption
        required property string styleKey
        Layout.fillWidth: true
        spacing: 4

        Label {
            text: colorRow.caption
            color: EduStyle.Style.textColor
            Layout.preferredWidth: 72
        }

        Repeater {
            model: panel.swatches

            Rectangle {
                id: swatch
                required property string modelData
                readonly property bool current:
                    String(panel.node.style[colorRow.styleKey]).toUpperCase() === modelData
                implicitWidth: 20
                implicitHeight: 20
                radius: 10
                color: modelData
                border.width: current ? 3 : 1
                border.color: current ? EduStyle.Style.textColor : EduStyle.Style.borderColor
                opacity: panel.editable ? 1 : 0.4
                Accessible.role: Accessible.Button
                Accessible.name: colorRow.caption + " " + modelData

                MouseArea {
                    anchors.fill: parent
                    enabled: panel.editable
                    onClicked: panel.manager.setStyle(
                        panel.node.id, colorRow.styleKey, swatch.modelData)
                }
            }
        }

        Button {
            text: "Más…"
            enabled: panel.editable
            Accessible.name: colorRow.caption + ": elegir otro color"
            onClicked: {
                colorDialog.selectedColor = String(panel.node.style[colorRow.styleKey])
                colorDialog.open()
            }
        }

        ColorDialog {
            id: colorDialog
            title: colorRow.caption
            onAccepted: panel.manager.setStyle(
                panel.node.id, colorRow.styleKey, selectedColor.toString().toUpperCase())
        }
    }

    component SliderRow: RowLayout {
        id: sliderRow
        required property string caption
        property alias from: slider.from
        property alias to: slider.to
        property alias stepSize: slider.stepSize
        property alias value: slider.value
        signal moved(real value)
        Layout.fillWidth: true
        spacing: 4

        Label {
            text: sliderRow.caption
            color: EduStyle.Style.textColor
            Layout.preferredWidth: 72
        }

        Slider {
            id: slider
            Layout.fillWidth: true
            enabled: panel.editable
            Accessible.name: sliderRow.caption
            onMoved: sliderRow.moved(value)
        }
    }

    SectionLabel {
        text: panel.isLayer ? "Propiedades de la capa" : "Propiedades del grupo"
    }

    TextField {
        Layout.fillWidth: true
        text: panel.node.name ? panel.node.name : ""
        enabled: panel.node.kind === "group" || panel.editable
        Accessible.name: "Nombre"
        onEditingFinished: panel.manager.rename(panel.node.id, text)
    }

    StyledCheckBox {
        Layout.fillWidth: true
        text: "Visible"
        checked: !!panel.node.visible
        Accessible.name: text
        onToggled: panel.manager.setVisible(panel.node.id, checked)
    }

    ColumnLayout {
        Layout.fillWidth: true
        visible: panel.isLayer
        spacing: 6

        StyledCheckBox {
            Layout.fillWidth: true
            text: "Bloqueada"
            checked: !!panel.node.locked
            Accessible.name: text
            onToggled: panel.manager.setLocked(panel.node.id, checked)
        }

        SliderRow {
            visible: panel.node.builtinKey !== "basemap"
            caption: "Opacidad"
            from: 0
            to: 1
            stepSize: 0.05
            value: panel.node.opacity === undefined ? 1 : panel.node.opacity
            onMoved: value => panel.manager.setOpacity(panel.node.id, value)
        }

        SectionLabel { text: "Fuentes asociadas"; visible: panel.node.builtinKey !== "basemap" }
        Repeater {
            model: panel.node.builtinKey === "basemap" ? [] : (panel.node.sources ? panel.node.sources : [])

            RowLayout {
                id: sourceRow
                required property var modelData
                Layout.fillWidth: true

                Label {
                    Layout.fillWidth: true
                    text: sourceRow.modelData.name
                    elide: Text.ElideRight
                    color: EduStyle.Style.textColor
                }

                Button {
                    text: "Quitar"
                    enabled: panel.editable
                    Accessible.name: "Quitar fuente " + sourceRow.modelData.name
                    onClicked: panel.manager.dissociateSource(
                        panel.node.id, sourceRow.modelData.id)
                }
            }
        }

        Loader {
            Layout.fillWidth: true
            active: !!panel.node.builtin && !!panel.layerStyles && !!panel.map
            visible: active
            sourceComponent: MapLayerStylesPanel {
                expanded: true
                only: panel.node.builtinKey
                layerStyles: panel.layerStyles
                map: panel.map
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: !panel.node.builtin
            spacing: 6

            SectionLabel { text: "Estilo" }
            ColorRow {
                visible: panel.geometryRenderers.indexOf("marker") >= 0
                    || panel.geometryRenderers.indexOf("line") >= 0
                caption: "Color"
                styleKey: "color"
            }
            SliderRow {
                visible: panel.geometryRenderers.indexOf("marker") >= 0
                caption: "Tamaño"
                from: 1
                to: 20
                stepSize: 1
                value: panel.node.style && panel.node.style.size ? panel.node.style.size : 6
                onMoved: value => panel.manager.setStyle(panel.node.id, "size", value)
            }
            SliderRow {
                visible: panel.geometryRenderers.indexOf("line") >= 0
                caption: "Grosor"
                from: 0.5
                to: 12
                stepSize: 0.5
                value: panel.node.style && panel.node.style.width ? panel.node.style.width : 2
                onMoved: value => panel.manager.setStyle(panel.node.id, "width", value)
            }
            ColorRow {
                visible: panel.geometryRenderers.indexOf("fill") >= 0
                caption: "Relleno"
                styleKey: "fillColor"
            }
            ColorRow {
                visible: panel.geometryRenderers.indexOf("outline") >= 0
                caption: "Contorno"
                styleKey: "outlineColor"
            }
            SliderRow {
                visible: panel.geometryRenderers.indexOf("outline") >= 0
                caption: "Grosor"
                from: 0.25
                to: 8
                stepSize: 0.25
                value: panel.node.style && panel.node.style.outlineWidth
                    ? panel.node.style.outlineWidth : 1
                onMoved: value => panel.manager.setStyle(panel.node.id, "outlineWidth", value)
            }
        }

        StyledCheckBox {
            Layout.fillWidth: true
            visible: panel.geometryRenderers.indexOf("marker") >= 0 && !panel.node.builtin
            text: "Mostrar nombres"
            checked: !!(panel.node.labels && panel.node.labels.enabled)
            enabled: panel.editable
            Accessible.name: text
            onToggled: panel.manager.setLabels(panel.node.id, checked)
        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: !!panel.node.filterable
            spacing: 6

            SectionLabel { text: "Filtros de esta capa" }

            Repeater {
                model: panel.node.filters ? panel.node.filters : []

                RowLayout {
                    id: filterRow
                    required property int index
                    required property var modelData
                    Layout.fillWidth: true

                    Label {
                        Layout.fillWidth: true
                        text: filterRow.modelData.property + " " + filterRow.modelData.op
                            + " " + filterRow.modelData.value
                        elide: Text.ElideRight
                        color: EduStyle.Style.textColor
                    }

                    Button {
                        text: "Quitar"
                        enabled: panel.editable
                        Accessible.name: "Quitar filtro " + filterRow.modelData.property
                        onClicked: {
                            const next = panel.node.filters.filter((_, i) => i !== filterRow.index)
                            panel.manager.setFilters(panel.node.id, JSON.stringify(next))
                        }
                    }
                }
            }

            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: 8
                rowSpacing: 4

                Label {
                    text: "Campo"
                    color: EduStyle.Style.textColor
                }

                ComboBox {
                    id: filterProperty
                    objectName: "layerFilterField"
                    Layout.fillWidth: true
                    model: panel.filterFields
                    textRole: "label"
                    enabled: panel.editable && panel.filterFields.length > 0
                    displayText: panel.filterFields.length > 0
                        ? currentText : "Sin campos disponibles"
                    Accessible.name: "Campo del filtro"
                }

                Label {
                    text: "Condición"
                    color: EduStyle.Style.textColor
                }

                ComboBox {
                    id: filterOperator
                    objectName: "layerFilterOperator"
                    Layout.fillWidth: true
                    model: panel.operatorChoices
                    textRole: "text"
                    enabled: panel.editable
                    Accessible.name: "Condición del filtro"
                }

                Label {
                    text: "Valor"
                    color: EduStyle.Style.textColor
                }

                ComboBox {
                    id: filterValue
                    objectName: "layerFilterValue"
                    Layout.fillWidth: true
                    editable: true
                    model: panel.fieldValues
                    enabled: panel.editable
                    Accessible.name: "Valor del filtro"
                    onModelChanged: editText = ""
                }
            }

            Label {
                Layout.fillWidth: true
                visible: panel.filterFields.length > 0
                wrapMode: Text.WordWrap
                color: EduStyle.Style.mutedTextColor
                text: filterValue.editText.trim().length > 0 && panel.currentField
                    ? "Se mostrarán solo los elementos donde «" + panel.currentField.label
                        + "» " + filterOperator.currentText + " «"
                        + filterValue.editText.trim() + "»."
                    : "Elige un campo, una condición y un valor (elígelo de la lista o escríbelo)."
            }

            Button {
                Layout.fillWidth: true
                text: "Agregar filtro"
                enabled: panel.editable && !!panel.currentField
                    && filterValue.editText.trim().length > 0
                Accessible.name: text
                onClicked: {
                    const raw = filterValue.editText.trim()
                    const numeric = panel.currentField.numeric === true
                    const value = numeric && !isNaN(Number(raw)) ? Number(raw) : raw
                    const next = (panel.node.filters ? panel.node.filters.slice() : [])
                    next.push({
                        property: panel.currentField.name,
                        op: panel.operatorChoices[filterOperator.currentIndex].op,
                        value: value
                    })
                    panel.manager.setFilters(panel.node.id, JSON.stringify(next))
                    filterValue.editText = ""
                }
            }
        }
    }

    TravelLayerSettings {
        Layout.fillWidth: true
        visible: !!panel.map && panel.map.travelEnabled
            && (panel.node.builtinKey === "origin" || panel.node.builtinKey === "reach")
        map: panel.map
        mapView: panel.map ? panel.map.webView : null
        kind: panel.node.builtinKey === "origin" ? "origin" : "reach"
    }
}
