pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

// Búsqueda de departamentos, provincias y distritos sobre el mapa.
Item {
    id: search
    required property var map
    property var results: []

    height: EduStyle.Style.mapStyleSelectorHeight
    visible: width >= 160
    z: 5

    function runSearch() {
        var query = placeSearchField.text
        if (!search.map.mapReady || !query.trim().length) {
            results = []
            return
        }
        search.map.webView.runJavaScript(
            "window.searchPlaces(" + JSON.stringify(query) + ")",
            function(json) {
                if (placeSearchField.text !== query)
                    return
                try {
                    results = JSON.parse(json)
                } catch (error) {
                    results = []
                }
            }
        )
    }

    function choose(place) {
        search.map.webView.runJavaScript(
            "window.focusPlace(" + JSON.stringify(place.level) + ","
                + JSON.stringify(place.code) + ")"
        )
        placeSearchField.text = place.label
        results = []
        placeSearchField.focus = false
    }

    function focusSearch() {
        placeSearchField.forceActiveFocus()
        placeSearchField.selectAll()
    }

    function clear() {
        placeSearchField.text = ""
        results = []
        if (search.map.mapReady)
            search.map.webView.runJavaScript("window.clearPlaceHighlight()")
    }

    StyledTextField {
        id: placeSearchField
        objectName: search.map.schoolMode ? "liveMapPlaceSearch" : "mapPlaceSearch"
        anchors.fill: parent
        enabled: search.map.mapReady
        placeholderText: "Buscar departamento, provincia o distrito"
        rightPadding: clearSearchButton.visible ? 36 : 8
        Accessible.name: "Buscar lugar en el mapa"
        onTextChanged: if (activeFocus) search.runSearch()
        Keys.onEscapePressed: function(event) {
            if (text.length === 0) {
                event.accepted = false
                return
            }
            search.clear()
        }
        Keys.onReturnPressed: {
            if (search.results.length)
                search.choose(search.results[0])
        }

        MouseArea {
            id: clearSearchButton
            objectName: "mapPlaceSearchClear"
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: 32
            height: 32
            visible: placeSearchField.text.length > 0
            cursorShape: Qt.PointingHandCursor
            Accessible.role: Accessible.Button
            Accessible.name: "Limpiar búsqueda"
            onClicked: search.clear()

            MaterialSymbol {
                anchors.centerIn: parent
                symbolName: "cancel"
                symbolColor: EduStyle.Style.mutedTextColor
            }
        }
    }

    Rectangle {
        objectName: "mapPlaceSearchResults"
        anchors.top: placeSearchField.bottom
        anchors.topMargin: 4
        anchors.left: parent.left
        anchors.right: parent.right
        height: Math.min(resultsList.contentHeight, 280) + 2
        visible: search.results.length > 0 && placeSearchField.activeFocus
        radius: EduStyle.Style.controlRadius
        color: EduStyle.Style.surfaceColor
        border.color: EduStyle.Style.borderColor

        ListView {
            id: resultsList
            anchors.fill: parent
            anchors.margins: 1
            clip: true
            model: search.results
            delegate: ItemDelegate {
                required property var modelData
                width: resultsList.width
                text: modelData.label + "\n" + modelData.subtitle
                font.pixelSize: EduStyle.Style.bodyFontSize
                Accessible.name: modelData.label + ", " + modelData.subtitle
                onClicked: search.choose(modelData)
            }
        }
    }
}
