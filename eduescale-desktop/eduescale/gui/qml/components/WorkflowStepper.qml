pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

Frame {
    id: root
    required property int workflowStep
    objectName: "wizardStepHeader"
    visible: true
    padding: 4
    background: Rectangle {
        radius: EduStyle.Style.cardRadius
        color: EduStyle.Style.surfaceColor
        border.color: EduStyle.Style.borderColor
    }

    RowLayout {
        id: workflowNavigation
        objectName: "workflowNavigation"
        anchors.fill: parent
        spacing: 4

        Repeater {
            model: [
                { label: "Configurar", icon: "tune" },
                { label: "Revisar", icon: "checklist" },
                { label: "En curso", icon: "sync" },
                { label: "Resultados", icon: "map" }
            ]

            delegate: Rectangle {
                id: workflowStepDelegate
                required property int index
                required property var modelData

                objectName: "workflowStep" + index
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                implicitHeight: Math.round(36 * EduStyle.Style.textScale)
                radius: height / 2
                color: index === root.workflowStep
                    ? EduStyle.Style.primarySubtleColor : "transparent"

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 8
                    anchors.rightMargin: 8
                    spacing: 6

                    MaterialSymbol {
                        objectName: "workflowStepIcon" + workflowStepDelegate.index
                        visible: workflowStepDelegate.index >= root.workflowStep
                        symbolName: workflowStepDelegate.modelData.icon
                        symbolSize: 18
                        symbolColor: workflowStepDelegate.index <= root.workflowStep
                            ? EduStyle.Style.primaryColor
                            : EduStyle.Style.mutedTextColor
                    }

                    Label {
                        visible: workflowStepDelegate.index < root.workflowStep
                        text: "✓"
                        color: EduStyle.Style.primaryColor
                        font.pixelSize: 18
                        font.weight: Font.DemiBold
                    }

                    Label {
                        Layout.fillWidth: true
                        text: workflowStepDelegate.modelData.label
                        elide: Text.ElideRight
                        color: workflowStepDelegate.index <= root.workflowStep
                            ? EduStyle.Style.primaryEmphasisColor
                            : EduStyle.Style.mutedTextColor
                        font.pixelSize: EduStyle.Style.smallFontSize
                        font.weight: workflowStepDelegate.index === root.workflowStep
                            ? Font.DemiBold : Font.Normal
                    }
                }
            }
        }
    }
}
