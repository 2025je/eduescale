pragma ComponentBehavior: Bound
import QtQuick

QtObject {
    id: manager

    required property var map
    required property var styleSelector
    required property var clusterControl
    required property var minutesControl
    required property var straightControl
    required property var roadControl
    required property var bandsControl
    required property var transportControl
    required property var speedControl

    property Timer saveTimer: Timer {
        interval: 300
        onTriggered: manager.saveState()
    }

    function scheduleStateSave() {
        if (map.stateReady && map.stateStore)
            saveTimer.restart()
    }

    function saveState() {
        if (!map.stateReady || !map.stateStore)
            return
        map.stateStore.saveUiState(map.schoolMode ? "resultsMap" : "selectionMap", JSON.stringify({
            camera: map.savedCamera,
            style: map.savedStyle || String(styleSelector.currentValue || "osm"),
            visible: map.schoolLocationsVisible,
            clustering: clusterControl.checked,
            minutes: minutesControl.value,
            straight: straightControl.checked,
            road: roadControl.checked,
            roadBands: bandsControl.checked,
            transport: transportControl.currentIndex,
            speed: speedControl.value
        }))
    }

    function restoreState() {
        if (!map.stateStore)
            return
        var state = JSON.parse(map.stateStore.loadUiState(map.schoolMode ? "resultsMap" : "selectionMap"))
        if (state.camera && Number.isFinite(state.camera.longitude)
                && Number.isFinite(state.camera.latitude) && Number.isFinite(state.camera.zoom)
                && Math.abs(state.camera.longitude) <= 180 && Math.abs(state.camera.latitude) <= 90
                && state.camera.zoom >= 1 && state.camera.zoom <= 19)
            map.savedCamera = state.camera
        if (typeof state.style === "string")
            map.savedStyle = state.style
        if (typeof state.visible === "boolean")
            map.schoolLocationsVisible = state.visible
        if (typeof state.clustering === "boolean")
            clusterControl.checked = state.clustering
        if (Number.isInteger(state.minutes) && state.minutes >= 1 && state.minutes <= 1440)
            minutesControl.value = state.minutes
        if (typeof state.straight === "boolean")
            straightControl.checked = state.straight
        if (typeof state.road === "boolean")
            roadControl.checked = state.road
        if (typeof state.roadBands === "boolean")
            bandsControl.checked = state.roadBands
        if (state.transport === 0 || state.transport === 1)
            transportControl.currentIndex = state.transport
        if (Number.isInteger(state.speed) && state.speed >= 1 && state.speed <= 200)
            speedControl.value = state.speed
        map.stateReady = true
    }
}
