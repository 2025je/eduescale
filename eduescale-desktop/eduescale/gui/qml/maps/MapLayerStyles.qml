pragma ComponentBehavior: Bound
import QtQuick

QtObject {
    id: layerStyles

    required property var map
    required property var mapView

    readonly property var backend: map.stateStore ? map.stateStore.layerStyles : null
    readonly property bool available: !!backend
    readonly property var styles: backend ? backend.styles : ({
        schools: {}, districts: {}, selectedDistricts: {}, routes: {}, roads: {}, reach: {}, origin: {}, visits: {}
    })
    readonly property var visits: backend ? backend.visits : ({})
    readonly property string selectedSchoolId: map.selectedSchoolForTravel
        ? String(map.selectedSchoolForTravel.schoolId || "") : ""
    readonly property string selectedVisitStatus: selectedSchoolId
        ? (visits[selectedSchoolId] || "") : ""

    function setStyle(group, key, value) {
        if (backend)
            backend.setStyle(group, key, value)
    }

    function resetStyles() {
        if (backend)
            backend.resetStyles()
    }

    function setVisit(schoolId, status) {
        if (backend)
            backend.setVisit(schoolId, status)
    }

    function sync() {
        if (backend && map.mapReady && mapView)
            mapView.runJavaScript("window.setLayerStyles(" + JSON.stringify(styles) + ")")
    }

    function syncVisits() {
        if (backend && map.mapReady && mapView)
            mapView.runJavaScript("window.setSchoolVisits(" + JSON.stringify(visits) + ")")
    }

    function syncRoute() {
        if (!backend || !map.mapReady || !mapView)
            return
        const details = map.selectedSchoolForTravel
        const controller = map.travelController
        const metrics = controller && controller.schoolMetrics
        const road = metrics && metrics.road && metrics.road.state === "ready"
            ? metrics.road : null
        const mode = styles.routes.path
        const metric = !metrics ? null
            : mode === "road" ? road
            : mode === "straight" ? metrics.straight
            : (road || metrics.straight)
        if (!details || !controller || !map.travelEnabled || !map.travelHasOrigin
                || controller.schoolMetricsSchoolId !== String(details.schoolId || "")
                || !metric || metric.state !== "ready") {
            mapView.runJavaScript("window.setRoute(null)")
            return
        }
        const route = backend.routeGeoJson(
            map.travelLongitude, map.travelLatitude,
            Number(details.longitud), Number(details.latitud),
            Number(metric.distanceKm), Number(metric.seconds),
            metric.shape || ""
        )
        mapView.runJavaScript("window.setRoute(" + route + ")")
    }

    function syncAll() {
        sync()
        syncVisits()
        syncRoute()
    }

    property Connections backendConnections: Connections {
        target: layerStyles.backend
        function onStylesChanged() { layerStyles.sync() }
        function onVisitsChanged() { layerStyles.syncVisits() }
    }
}
