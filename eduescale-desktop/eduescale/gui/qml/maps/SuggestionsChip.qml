import QtQuick
import QtQuick.Controls

// El listado de distritos del alcance queda minimizado como aviso sobre el mapa.
Rectangle {
    id: chip
    property int count: 0
    signal requested()

    objectName: "travelDistrictSuggestionsChip"
    z: 50
    width: chipRow.implicitWidth + 28
    height: 40
    radius: 20
    color: "#D97706"
    border.color: "#FFFFFF"
    border.width: 2
    Accessible.role: Accessible.Button
    Accessible.name: "Ver distritos dentro del área de alcance"

    SequentialAnimation on opacity {
        running: chip.visible
        loops: Animation.Infinite
        NumberAnimation { to: 0.65; duration: 700 }
        NumberAnimation { to: 1; duration: 700 }
    }

    Row {
        id: chipRow
        anchors.centerIn: parent
        spacing: 8
        Label {
            text: "⚠"
            color: "#FFFFFF"
            font.bold: true
            anchors.verticalCenter: parent.verticalCenter
        }
        Label {
            text: chip.count > 0
                ? chip.count + " distritos en el alcance"
                : "Distritos del alcance"
            color: "#FFFFFF"
            font.bold: true
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: chip.requested()
    }
}
