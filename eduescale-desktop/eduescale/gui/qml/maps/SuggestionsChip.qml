import QtQuick
import QtQuick.Controls
import EduEscale.Gui.Styles 1.0 as EduStyle

// El listado de distritos del alcance queda minimizado como aviso sobre el mapa.
Button {
    id: chip
    property int count: 0
    signal requested()

    objectName: "travelDistrictSuggestionsChip"
    z: 50
    width: chipRow.implicitWidth + 28
    height: Math.round(40 * EduStyle.Style.textScale)
    Accessible.name: "Ver distritos dentro del área de alcance"
    onClicked: chip.requested()

    background: Rectangle {
        radius: height / 2
        color: EduStyle.Style.highContrast ? EduStyle.Style.primaryColor : "#9A5000"
        border.color: chip.activeFocus ? EduStyle.Style.textColor : EduStyle.Style.surfaceColor
        border.width: 2
    }

    contentItem: Row {
        id: chipRow
        anchors.centerIn: parent
        spacing: 8
        Label {
            text: "⚠"
            color: EduStyle.Style.highContrast ? EduStyle.Style.primaryTextColor : "#FFFFFF"
            font.bold: true
            anchors.verticalCenter: parent.verticalCenter
        }
        Label {
            text: chip.count > 0
                ? chip.count + " distritos en el alcance"
                : "Distritos del alcance"
            color: EduStyle.Style.highContrast ? EduStyle.Style.primaryTextColor : "#FFFFFF"
            font.bold: true
            anchors.verticalCenter: parent.verticalCenter
        }
    }

}
