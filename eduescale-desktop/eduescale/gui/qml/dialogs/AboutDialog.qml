pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

StyledDialog {
    id: root
    objectName: "aboutDialog"
    required property var viewModel
    readonly property var info: viewModel.aboutInfo
    property string section: "components"

    function sourceValue(value) {
        return value ? value : "Desconocida"
    }

    function sourceDescription(title, source) {
        return title + "\n"
            + "Proveedor: " + sourceValue(source.provider) + "\n"
            + "Fuente: " + sourceValue(source.url) + "\n"
            + "Versión: " + sourceValue(source.version) + "\n"
            + "Fecha de la fuente: " + sourceValue(source.source_date) + "\n"
            + "Fecha de generación: " + sourceValue(source.generated_at)
    }

    title: "Acerca de EduEscale"
    modal: true
    anchors.centerIn: parent
    width: Math.min(parent.width - 40, 820)
    height: Math.min(parent.height - 40, 640)
    standardButtons: Dialog.NoButton
    onClosed: section = "components"

    contentItem: ColumnLayout {
        spacing: 12

        RowLayout {
            Layout.fillWidth: true
            spacing: 12

            Image {
                Layout.preferredWidth: 48
                Layout.preferredHeight: 48
                source: "qrc:/eduescale/gui/assets/edutrack-logo.png"
                fillMode: Image.PreserveAspectFit
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

                Label {
                    objectName: "aboutApplicationLabel"
                    text: root.info.application.name
                    color: EduStyle.Style.textColor
                    font.pixelSize: EduStyle.Style.appTitleFontSize
                    font.weight: Font.DemiBold
                }

                Label {
                    objectName: "aboutVersionLabel"
                    text: "Versión " + root.info.application.version
                    color: EduStyle.Style.textColor
                }

                Label {
                    objectName: "aboutLicenseLabel"
                    Layout.fillWidth: true
                    text: "Licencia " + root.info.application.license + " · "
                        + root.info.application.copyright
                    color: EduStyle.Style.mutedTextColor
                    wrapMode: Text.WordWrap
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            StyledButton {
                objectName: "checkDesktopUpdatesButton"
                text: "Buscar actualizaciones"
                enabled: !root.viewModel.updates.busy
                onClicked: root.viewModel.updates.check()
            }

            Label {
                objectName: "desktopUpdateStatus"
                Layout.fillWidth: true
                text: root.viewModel.updates.status
                color: EduStyle.Style.mutedTextColor
                wrapMode: Text.WordWrap
                textFormat: Text.PlainText
            }

            StyledButton {
                objectName: "openDesktopUpdateButton"
                text: "Abrir descarga"
                visible: root.viewModel.updates.available
                onClicked: root.viewModel.updates.openRelease()
            }
        }

        ScrollView {
            objectName: "desktopUpdateNotes"
            Layout.fillWidth: true
            Layout.preferredHeight: 80
            visible: root.viewModel.updates.available && root.viewModel.updates.notes.length > 0
            clip: true

            TextArea {
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                text: root.viewModel.updates.notes
                color: EduStyle.Style.textColor
                background: null
            }
        }

        RowLayout {
            spacing: 8

            StyledButton {
                objectName: "aboutComponentsButton"
                text: "Componentes (" + root.info.components.length + ")"
                variant: root.section === "components" ? "primary" : "secondary"
                onClicked: root.section = "components"
            }

            StyledButton {
                objectName: "aboutLicenseButton"
                text: "Licencia de EduEscale"
                variant: root.section === "license" ? "primary" : "secondary"
                onClicked: root.section = "license"
            }

            StyledButton {
                objectName: "aboutGeographicButton"
                text: "Datos geográficos"
                variant: root.section === "geographic" ? "primary" : "secondary"
                onClicked: root.section = "geographic"
            }
        }

        Label {
            Layout.fillWidth: true
            visible: root.section === "components"
            text: "EduEscale usa los siguientes componentes de terceros, "
                + "cada uno bajo su propia licencia. Las dependencias compartidas "
                + "aparecen en cada proyecto que las utiliza; «Directa» y «Transitiva» "
                + "se refieren a ese proyecto."
            color: EduStyle.Style.mutedTextColor
            wrapMode: Text.WordWrap
        }

        ListView {
            id: componentList
            objectName: "aboutComponentList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: root.section === "components"
            clip: true
            spacing: 4
            model: root.info.components

            section.property: "category"
            section.delegate: Label {
                required property string section
                width: componentList.width
                topPadding: 8
                text: section
                color: EduStyle.Style.textColor
                font.weight: Font.DemiBold
            }

            delegate: Frame {
                id: componentDelegate
                required property var modelData
                width: componentList.width - componentScrollBar.width
                padding: 8

                background: Rectangle {
                    radius: EduStyle.Style.controlRadius
                    color: EduStyle.Style.subtleSurfaceColor
                    border.color: EduStyle.Style.borderColor
                }

                RowLayout {
                    anchors.fill: parent
                    spacing: 12

                    Label {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 0
                        text: componentDelegate.modelData.name
                        color: EduStyle.Style.textColor
                        elide: Text.ElideRight
                    }

                    Label {
                        Layout.preferredWidth: 110
                        text: componentDelegate.modelData.version
                            ? "v" + componentDelegate.modelData.version : "Sin versión"
                        horizontalAlignment: Text.AlignLeft
                        color: EduStyle.Style.mutedTextColor
                        elide: Text.ElideRight
                    }

                    Label {
                        Layout.preferredWidth: 90
                        text: componentDelegate.modelData.direct ? "Directa" : "Transitiva"
                        color: EduStyle.Style.mutedTextColor
                    }

                    Label {
                        Layout.preferredWidth: 220
                        text: componentDelegate.modelData.license
                        color: EduStyle.Style.textColor
                        horizontalAlignment: Text.AlignRight
                        elide: Text.ElideRight
                    }
                }
            }

            ScrollBar.vertical: StyledScrollBar {
                id: componentScrollBar
                policy: ScrollBar.AsNeeded
            }
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: root.section === "license"
            clip: true

            TextArea {
                objectName: "aboutLicenseText"
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                text: root.info.application.licenseText
                color: EduStyle.Style.textColor
                background: null
            }
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: root.section === "geographic"
            clip: true

            TextArea {
                objectName: "aboutGeographicText"
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                text: root.sourceDescription("Límites distritales", root.info.geographicSources.districts)
                    + "\nLímites derivados: "
                    + (root.info.geographicSources.districts.derived_boundaries.length
                       ? root.info.geographicSources.districts.derived_boundaries.join(", ")
                       : "Ninguno registrado")
                    + "\nLos límites derivados son aproximados y no sirven para fines legales o catastrales."
                    + "\n\n"
                    + root.sourceDescription("Plazas", root.info.geographicSources.plazas)
                color: EduStyle.Style.textColor
                background: null
            }
        }

        StyledButton {
            objectName: "closeAboutButton"
            Layout.alignment: Qt.AlignRight
            text: "Cerrar"
            variant: "secondary"
            Accessible.name: "Cerrar Acerca de"
            onClicked: root.close()
        }
    }
}
