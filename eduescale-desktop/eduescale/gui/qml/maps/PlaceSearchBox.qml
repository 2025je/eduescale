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
    onResultsChanged: resultsList.currentIndex = results.length ? 0 : -1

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
        placeholderText: "Buscar lugar, colegio o coordenadas"
        rightPadding: clearSearchButton.visible ? clearSearchButton.width + 4 : 8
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
                search.choose(search.results[resultsList.currentIndex])
        }
        Keys.onDownPressed: {
            if (search.results.length) {
                resultsList.currentIndex = Math.min(resultsList.currentIndex + 1, search.results.length - 1)
                resultsList.positionViewAtIndex(resultsList.currentIndex, ListView.Contain)
            }
        }
        Keys.onUpPressed: {
            if (search.results.length) {
                resultsList.currentIndex = Math.max(resultsList.currentIndex - 1, 0)
                resultsList.positionViewAtIndex(resultsList.currentIndex, ListView.Contain)
            }
        }

        Button {
            id: clearSearchButton
            objectName: "mapPlaceSearchClear"
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: Math.round(32 * EduStyle.Style.textScale)
            height: width
            visible: placeSearchField.text.length > 0
            Accessible.name: "Limpiar búsqueda"
            onClicked: search.clear()
            background: Rectangle {
                color: "transparent"
                radius: height / 2
                border.width: clearSearchButton.activeFocus ? 2 : 0
                border.color: EduStyle.Style.primaryColor
            }

            contentItem: MaterialSymbol {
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
            objectName: search.map.schoolMode ? "liveMapPlaceSearchList" : "mapPlaceSearchList"
            anchors.fill: parent
            anchors.margins: 1
            clip: true
            model: search.results
            delegate: ItemDelegate {
                required property var modelData
                required property int index
                width: resultsList.width
                text: modelData.label + "\n" + modelData.subtitle
                font.pixelSize: EduStyle.Style.bodyFontSize
                Accessible.name: modelData.label + ", " + modelData.subtitle
                highlighted: index === resultsList.currentIndex
                onClicked: search.choose(modelData)
            }
        }
    }
}
