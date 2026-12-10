pragma ComponentBehavior: Bound
import QtQuick

QtObject {
    required property var map
    required property var mapView
    required property var popup
    required property var recalculateTimer
    required property var districtSuggestionTimer
    required property var selectedSchoolTimer
    required property var straightControl
    required property var roadControl
    required property var bandsControl
    required property var minutesControl
    required property var transportControl
    required property var speedControl

    function syncTravelEnabled() {
        if (map.mapReady)
            mapView.runJavaScript("window.setTravelEnabled(" + JSON.stringify(map.travelEnabled) + ")")
        if (!map.travelEnabled) {
            recalculateTimer.stop()
            selectedSchoolTimer.stop()
            popup.close()
            map.travelHasOrigin = false
            map.waitingForTravelOrigin = false
            if (map.travelController) {
                map.travelController.invalidate()
                map.travelController.clearSchoolMetrics()
            }
        }
    }

    function calculateTravel() {
        recalculateTimer.stop()
        if (!straightControl.checked && !roadControl.checked) {
            invalidateTravel()
            return
        }
        var controller = map.travelController
        var roadReady = controller.roadGraph.supported
            && controller.roadGraph.available
            && minutesControl.value <= controller.maxRoadAreaMinutes
        controller.calculate(
            map.travelLatitude, map.travelLongitude, minutesControl.value,
            straightControl.checked
                ? (roadControl.checked && roadReady ? "both" : "straight")
                : "road",
            transportControl.currentIndex === 0 ? "auto" : "pedestrian",
            speedControl.value,
            roadControl.checked && roadReady && bandsControl.checked
        )
    }

    function changeTravelAreas() {
        scheduleTravel()
        scheduleSelectedSchoolTravel()
    }

    function scheduleTravelDistrictSuggestions() {
        if (!map.autoSuggestTravelDistricts || !map.mapReady || !map.travelController
                || !map.travelEnabled || !map.travelController.hasArea
                || map.travelController.busy || map.travelSuggestionHandled)
            return
        map.travelSuggestionHandled = true
        districtSuggestionTimer.restart()
    }

    function requestTravelDistrictSuggestions() {
        if (!map.autoSuggestTravelDistricts || !map.mapReady || !map.travelController
                || !map.travelController.hasArea || map.travelController.busy)
            return
        map.travelSuggestionHandled = true
        map.findingTravelDistricts = true
        map.travelError = ""
        mapView.runJavaScript(
            "window.suggestDistrictsWithinTravelArea("
                + JSON.stringify(straightControl.checked) + ","
                + JSON.stringify(roadControl.checked) + ")"
        )
    }

    function scheduleTravel() {
        invalidateTravel()
        if (map.travelController && map.travelEnabled && map.travelHasOrigin && map.visible
                && (straightControl.checked || roadControl.checked))
            recalculateTimer.restart()
    }

    function invalidateTravel() {
        recalculateTimer.stop()
        if (map.travelController)
            map.travelController.invalidate()
    }

    function scheduleSelectedSchoolTravel() {
        if (!map.travelController || !map.travelEnabled || !map.travelHasOrigin
                || !map.selectedSchoolForTravel
                || (!straightControl.checked && !roadControl.checked)) {
            selectedSchoolTimer.stop()
            if (map.travelController)
                map.travelController.clearSchoolMetrics()
            return
        }
        map.travelController.clearSchoolMetrics()
        selectedSchoolTimer.restart()
    }

    function refreshSelectedSchoolTravel() {
        var details = map.selectedSchoolForTravel
        if (!details || !map.travelController || !map.travelEnabled || !map.travelHasOrigin) {
            if (map.travelController)
                map.travelController.clearSchoolMetrics()
            return
        }
        map.travelController.calculateSchoolDistanceTime(
            String(details.schoolId || ""),
            map.travelLatitude,
            map.travelLongitude,
            Number(details.latitud),
            Number(details.longitud),
            straightControl.checked && roadControl.checked ? "both"
                : straightControl.checked ? "straight" : "road",
            transportControl.currentIndex === 0 ? "auto" : "pedestrian",
            speedControl.value
        )
    }
}
