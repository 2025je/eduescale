pragma ComponentBehavior: Bound
import QtQuick

QtObject {
    id: layer

    required property var map
    required property var mapView
    required property var clusterControl
    property var pendingSchoolBatches: []
    property var schoolPointIds: new Set()
    readonly property int maxSchoolLocationsPerUpdate: 500
    property int schoolPointCount: 0
    property bool schoolFitPending: false
    property string schoolMapBoundsJson: ""
    property real schoolMapZoom: 0
    signal locationsBatchSent(int count)

    property Timer batchTimer: Timer {
        interval: 50
        repeat: false
        onTriggered: layer.flushSchoolLocations()
    }

    function appendSchoolLocations(locations) {
        if (!locations || typeof locations.length !== "number" || !locations.length)
            return
        for (let location of locations) {
            if (location && typeof location.schoolId === "string"
                    && location.schoolId.length && !schoolPointIds.has(location.schoolId)) {
                schoolPointIds.add(location.schoolId)
                schoolPointCount++
            }
        }
        pendingSchoolBatches.push({locations: locations, offset: 0})
        if (map.mapReady && !batchTimer.running)
            batchTimer.start()
    }

    function flushSchoolLocations() {
        if (!map.mapReady)
            return
        if (!pendingSchoolBatches.length) {
            fitSchoolLocationsIfReady()
            return
        }
        var locations = []
        while (locations.length < maxSchoolLocationsPerUpdate
                && pendingSchoolBatches.length) {
            let batch = pendingSchoolBatches[0]
            let count = Math.min(
                maxSchoolLocationsPerUpdate - locations.length,
                batch.locations.length - batch.offset
            )
            for (let index = 0; index < count; index++)
                locations.push(batch.locations[batch.offset + index])
            batch.offset += count
            if (batch.offset === batch.locations.length)
                pendingSchoolBatches.shift()
        }
        if (locations.length) {
            if (map.stateStore && map.stateStore.mapFuzzySearch)
                map.stateStore.mapFuzzySearch.updateSchools(map.objectName, JSON.stringify(locations))
            mapView.runJavaScript("window.appendSchoolLocations(" + JSON.stringify(locations) + ")")
            locationsBatchSent(locations.length)
        }
        if (pendingSchoolBatches.length)
            batchTimer.start()
        else
            fitSchoolLocationsIfReady()
    }

    function fitSchoolLocations() {
        if (!schoolPointCount)
            return
        schoolFitPending = true
        if (map.mapReady && !batchTimer.running)
            flushSchoolLocations()
    }

    function fitSchoolLocationsIfReady() {
        if (!map.mapReady || !schoolFitPending || pendingSchoolBatches.length)
            return
        schoolFitPending = false
        mapView.runJavaScript("window.fitSchoolFeatures()")
    }

    function focusSchool(longitude, latitude) {
        if (map.mapReady)
            mapView.runJavaScript(
                "window.focusSchool(" + Number(longitude) + ","
                    + Number(latitude) + ")"
            )
    }

    function clearSchoolLocations() {
        if (map.stateStore && map.stateStore.mapFuzzySearch)
            map.stateStore.mapFuzzySearch.clearSchools(map.objectName)
        batchTimer.stop()
        pendingSchoolBatches = []
        schoolPointIds.clear()
        schoolPointCount = 0
        schoolFitPending = false
        schoolMapBoundsJson = ""
        schoolMapZoom = 0
        if (map.mapReady)
            mapView.runJavaScript("window.clearSchoolLocations()")
    }

    function removeSchoolLocations(ids) {
        if (map.stateStore && map.stateStore.mapFuzzySearch)
            map.stateStore.mapFuzzySearch.removeSchools(map.objectName, JSON.stringify(ids))
        var removed = new Set(ids)
        var remaining = []
        for (let batch of pendingSchoolBatches) {
            let locations = batch.locations.slice(batch.offset).filter(
                location => !removed.has(location.schoolId))
            if (locations.length)
                remaining.push({locations: locations, offset: 0})
        }
        pendingSchoolBatches = remaining
        for (let id of removed) {
            if (schoolPointIds.delete(id))
                schoolPointCount--
        }
        if (map.mapReady)
            mapView.runJavaScript("window.removeSchoolLocations(" + JSON.stringify(ids) + ")")
    }

    function syncSchoolMode() {
        if (map.mapReady)
            mapView.runJavaScript("window.setSchoolMode(" + JSON.stringify(map.schoolMode) + ")")
    }

    function syncSchoolOverlay() {
        if (map.mapReady)
            mapView.runJavaScript("window.setSchoolOverlay(" + JSON.stringify(map.schoolOverlay) + ")")
    }

    function syncSchoolClustering() {
        if (map.mapReady)
            mapView.runJavaScript("window.setSchoolClustering(" + JSON.stringify(clusterControl.checked) + ")")
    }

    function syncSchoolsVisible() {
        if (map.mapReady)
            mapView.runJavaScript("window.setSchoolsVisible(" + JSON.stringify(map.schoolLocationsVisible) + ")")
    }
}
