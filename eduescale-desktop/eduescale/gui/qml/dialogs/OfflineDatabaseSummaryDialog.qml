pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

StyledDialog {
    id: root
    objectName: "offlineDatabaseSummaryDialog"
    required property var viewModel
    title: "Resumen de colegios por ubicación"
    modal: true
    anchors.centerIn: parent
    width: Math.min(parent.width - 40, 760)
    height: Math.min(parent.height - 40, 560)
    standardButtons: Dialog.NoButton

    contentItem: ColumnLayout {
        spacing: 10

        Label {
            Layout.fillWidth: true
            text: {
                var summary = root.viewModel.offlineDatabaseLocationSummary
                return summary.total_schools.toLocaleString()
                    + " colegios · "
                    + summary.department_count.toLocaleString()
                    + " departamentos · "
                    + summary.province_count.toLocaleString()
                    + " provincias · "
                    + summary.district_count.toLocaleString()
                    + " distritos"
            }
            color: EduStyle.Style.mutedTextColor
            wrapMode: Text.WordWrap
        }

        RowLayout {
            Layout.fillWidth: true
            Label {
                Layout.fillWidth: true
                text: "Departamento / provincia / distrito"
                font.weight: Font.DemiBold
                color: EduStyle.Style.textColor
            }
            Label {
                Layout.preferredWidth: 90
                text: "Colegios"
                horizontalAlignment: Text.AlignRight
                font.weight: Font.DemiBold
                color: EduStyle.Style.textColor
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: root.viewModel.offlineDatabaseLocationSummary.locations.length === 0
            radius: EduStyle.Style.controlRadius
            color: EduStyle.Style.subtleSurfaceColor
            border.color: EduStyle.Style.borderColor

            Label {
                anchors.centerIn: parent
                text: "La base no contiene colegios."
                color: EduStyle.Style.mutedTextColor
            }
        }

        ListView {
            id: offlineDatabaseLocationList
            objectName: "offlineDatabaseLocationList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 4
            visible: root.viewModel.offlineDatabaseLocationSummary.locations.length > 0
            model: root.viewModel.offlineDatabaseLocationSummary.locations

            delegate: Frame {
                id: locationDelegate
                required property var modelData
                width: offlineDatabaseLocationList.width
                    - offlineDatabaseLocationScrollBar.width
                padding: 8

                background: Rectangle {
                    radius: EduStyle.Style.controlRadius
                    color: EduStyle.Style.subtleSurfaceColor
                    border.color: EduStyle.Style.borderColor
                }

                RowLayout {
                    anchors.fill: parent
                    Label {
                        Layout.fillWidth: true
                        text: locationDelegate.modelData.region + " / " + locationDelegate.modelData.province
                            + " / " + locationDelegate.modelData.district
                        color: EduStyle.Style.textColor
                        wrapMode: Text.WordWrap
                    }
                    Label {
                        Layout.preferredWidth: 90
                        text: locationDelegate.modelData.schools.toLocaleString()
                        color: EduStyle.Style.textColor
                        horizontalAlignment: Text.AlignRight
                    }
                }
            }

            ScrollBar.vertical: StyledScrollBar {
                id: offlineDatabaseLocationScrollBar
                objectName: "offlineDatabaseLocationScrollBar"
                policy: ScrollBar.AsNeeded
            }
        }

        StyledButton {
            objectName: "closeOfflineDatabaseSummaryButton"
            Layout.alignment: Qt.AlignRight
            text: "Cerrar"
            variant: "secondary"
            Accessible.name: "Cerrar resumen por ubicación"
            onClicked: root.close()
        }
    }
}
