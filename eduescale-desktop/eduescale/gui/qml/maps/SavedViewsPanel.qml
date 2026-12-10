pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

// Guarda y recupera la cámara, la visibilidad y el orden de las capas con un nombre.
ColumnLayout {
    id: panel
    required property var manager
    required property var map
    readonly property var names: manager.savedViews

    objectName: "savedViewsPanel"
    spacing: 6

    function save() {
        const name = nameField.text.trim()
        if (!name.length)
            return
        panel.manager.saveView(name, JSON.stringify(panel.map.savedCamera || {}))
        nameField.text = ""
    }

    function apply() {
        if (viewCombo.currentIndex < 0)
            return
        const camera = panel.manager.applyView(panel.names[viewCombo.currentIndex])
        if (camera.length > 2 && panel.map.mapReady)
            panel.map.webView.runJavaScript("window.restoreMapCamera(" + camera + ")")
    }

    Label {
        text: "Vistas guardadas"
        font.bold: true
        color: EduStyle.Style.mutedTextColor
    }

    RowLayout {
        Layout.fillWidth: true

        ComboBox {
            id: viewCombo
            objectName: "savedViewsCombo"
            Layout.fillWidth: true
            model: panel.names
            displayText: panel.names.length > 0 ? currentText : "Sin vistas guardadas"
            enabled: panel.names.length > 0
            Accessible.name: "Vistas guardadas"
        }

        Button {
            objectName: "savedViewApply"
            text: "Aplicar"
            enabled: panel.names.length > 0
            Accessible.name: "Aplicar vista"
            onClicked: panel.apply()
        }

        Button {
            text: "Borrar"
            enabled: panel.names.length > 0
            Accessible.name: "Borrar vista"
            onClicked: panel.manager.deleteView(panel.names[viewCombo.currentIndex])
        }
    }

    RowLayout {
        Layout.fillWidth: true

        StyledTextField {
            id: nameField
            objectName: "savedViewName"
            Layout.fillWidth: true
            placeholderText: "Nombre de la vista actual"
            Accessible.name: "Nombre de la vista"
            Keys.onReturnPressed: panel.save()
        }

        Button {
            objectName: "savedViewSave"
            text: "Guardar"
            enabled: nameField.text.trim().length > 0
            Accessible.name: "Guardar vista"
            onClicked: panel.save()
        }
    }
}
