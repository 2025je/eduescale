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
    property int searchRevision: 0
    property string searchError: ""
    onResultsChanged: resultsList.currentIndex = results.length ? 0 : -1

    height: EduStyle.Style.mapStyleSelectorHeight
    visible: width >= 160
    z: 5

    function runSearch() {
        var query = placeSearchField.text
        var revision = ++search.searchRevision
        search.searchError = ""
        if (!search.map.mapReady || !query.trim().length) {
            results = []
            return
        }
        search.map.webView.runJavaScript(
            "window.searchPlaces(" + JSON.stringify(query) + ")",
            function(json) {
                if (search.searchRevision !== revision || placeSearchField.text !== query)
                    return
                try {
                    results = JSON.parse(json)
                } catch (error) {
                    results = []
                    search.searchError = "No se pudo buscar en el mapa."
                    console.warn("Error al leer resultados del mapa:", error)
                }
                if (query.trim().length >= 3 && search.map.stateStore
                        && search.map.stateStore.mapFuzzySearch) {
                    search.map.webView.runJavaScript("window.searchCandidates()", function(candidates) {
                        if (search.searchRevision !== revision || placeSearchField.text !== query)
                            return
                        search.map.stateStore.mapFuzzySearch.search(
                            search.map.objectName + ":" + revision, query, candidates)
                    })
                }
            }
        )
    }

    Timer {
        id: searchDelay
        interval: 200
        repeat: false
        onTriggered: search.runSearch()
    }

    Connections {
        target: search.map.stateStore ? search.map.stateStore.mapFuzzySearch : null
        function onIndexChanged(owner) {
            if (owner === search.map.objectName && placeSearchField.activeFocus
                    && placeSearchField.text.trim().length >= 3) {
                ++search.searchRevision
                search.results = []
                searchDelay.restart()
            }
        }
        function onCompleted(owner, query, json) {
            if (owner !== search.map.objectName + ":" + search.searchRevision
                    || placeSearchField.text !== query)
                return
            try {
                const existing = search.results.slice()
                const matches = JSON.parse(json)
                for (let i = 0; i < matches.length; i++) {
                    const match = matches[i]
                    if (!existing.some(item => item.level === match.level && item.code === match.code))
                        existing.push(match)
                }
                search.results = existing
            } catch (error) {
                search.searchError = "No se pudieron leer las sugerencias."
                console.warn("Error al leer sugerencias:", error)
            }
        }
        function onFailed(owner, query, message) {
            if (owner === search.map.objectName + ":" + search.searchRevision
                    && placeSearchField.text === query)
                search.searchError = "No se pudieron obtener sugerencias: " + message
        }
    }

    function choose(place) {
        ++search.searchRevision
        searchDelay.stop()
        search.map.webView.runJavaScript(
            "window.focusPlace(" + JSON.stringify(place.level) + ","
                + JSON.stringify(place.code) + ")"
        )
        placeSearchField.focus = false
        placeSearchField.text = place.label
        results = []
    }

    function focusSearch() {
        placeSearchField.forceActiveFocus()
        placeSearchField.selectAll()
    }

    function clear() {
        ++search.searchRevision
        searchDelay.stop()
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
        onTextChanged: if (activeFocus) {
            ++search.searchRevision
            search.results = []
            searchDelay.restart()
        }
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

            Label {
                anchors.top: parent.bottom
                anchors.left: parent.left
                visible: search.searchError.length > 0
                text: search.searchError
                color: EduStyle.Style.mutedTextColor
            }
        }
    }
}
