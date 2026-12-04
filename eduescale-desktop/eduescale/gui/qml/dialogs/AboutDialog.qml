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
    property bool showLicense: false

    title: "Acerca de EduEscale"
    modal: true
    anchors.centerIn: parent
    width: Math.min(parent.width - 40, 820)
    height: Math.min(parent.height - 40, 640)
    standardButtons: Dialog.NoButton
    onClosed: showLicense = false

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
            spacing: 8

            StyledButton {
                objectName: "aboutComponentsButton"
                text: "Componentes (" + root.info.components.length + ")"
                variant: root.showLicense ? "secondary" : "primary"
                onClicked: root.showLicense = false
            }

            StyledButton {
                objectName: "aboutLicenseButton"
                text: "Licencia de EduEscale"
                variant: root.showLicense ? "primary" : "secondary"
                onClicked: root.showLicense = true
            }
        }

        Label {
            Layout.fillWidth: true
            visible: !root.showLicense
            text: "EduEscale usa los siguientes componentes de terceros, "
                + "cada uno bajo su propia licencia."
            color: EduStyle.Style.mutedTextColor
            wrapMode: Text.WordWrap
        }

        ListView {
            id: componentList
            objectName: "aboutComponentList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: !root.showLicense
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
                        text: modelData.name
                        color: EduStyle.Style.textColor
                        elide: Text.ElideRight
                    }

                    Label {
                        Layout.preferredWidth: 110
                        text: modelData.version ? "v" + modelData.version : "Sin versión"
                        horizontalAlignment: Text.AlignLeft
                        color: EduStyle.Style.mutedTextColor
                        elide: Text.ElideRight
                    }

                    Label {
                        Layout.preferredWidth: 90
                        text: modelData.direct ? "Directa" : "Transitiva"
                        color: EduStyle.Style.mutedTextColor
                    }

                    Label {
                        Layout.preferredWidth: 220
                        text: modelData.license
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
            visible: root.showLicense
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
