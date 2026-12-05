pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtWebChannel
import QtWebEngine
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

Rectangle {
    id: root
    objectName: "districtMap"
    color: EduStyle.Style.subtleSurfaceColor
    radius: EduStyle.Style.cardRadius
    border.color: EduStyle.Style.borderColor
    border.width: 1
    clip: true

    property var departmentMetadata: ({})
    property var provinceMetadata: ({})
    property var districtCodes: []
    property string mapLevel: "department"
    property bool schoolMode: false
    property bool schoolOverlay: false
    property bool schoolOverlayControl: false
    property bool schoolLocationsVisible: true
    property var travelController: null
    property var basemapController: null
    property var stateStore: null
    property bool stateReady: false
    property bool cameraRestored: false
    property var savedCamera: null
    property string savedStyle: ""
    property string appliedBasemapUrl: ""
    readonly property int baseMapStyleCount: 8
    property bool travelEnabled: false
    property bool controlsExpanded: true
    property bool autoSuggestTravelDistricts: false
    property bool travelSuggestionHandled: false
    property bool findingTravelDistricts: false
    property bool travelHasOrigin: false
    property real travelLatitude: 0
    property real travelLongitude: 0
    property string travelOriginDistrict: ""
    property bool waitingForTravelOrigin: false
    property string travelError: ""
    property var selectedSchoolForTravel: null
    readonly property bool travelStraightEnabled: travelStraightCheckBox.checked
    readonly property bool travelRoadEnabled: travelRoadCheckBox.checked
    readonly property bool travelRoadGraphAvailable: !!travelController
        && travelController.roadGraph.available
    readonly property alias mapSurfaceItem: mapSurface
    readonly property bool maximized: fullscreenPopup.visible
    property var pendingSchoolBatches: []
    readonly property int maxSchoolLocationsPerUpdate: 500
    property int schoolPointCount: 0
    property bool schoolFitPending: false
    property string schoolMapBoundsJson: ""
    property real schoolMapZoom: 0
    property var parentCodes: []
    property var selectionCodes: []
    property var selectedCodes: []
    property string loadingError: ""
    property bool mapReady: false
    property int mapRequestId: 0
    property int renderedFeatureCount: 0
    property real mapZoom: 0
    property string mapBoundsJson: ""
    property real mapMinimumZoom: 0
    readonly property int featureCount: districtCodes.length
    signal districtsSuggested(var suggestions, var parameters, var controller)
    signal offlineSchoolVisibilityChanged(bool visible)
    readonly property int expectedFeatureCount: {
        if (mapLevel === "department")
            return Object.keys(departmentMetadata).length

        var count = 0
        if (mapLevel === "province") {
            let provinceCodes = Object.keys(provinceMetadata)
            for (let index = 0; index < provinceCodes.length; index++) {
                let province = provinceMetadata[provinceCodes[index]]
                if (parentCodes.indexOf(province.departmentCode) >= 0)
                    count++
            }
            return count
        }
        if (parentCodes.length === 0)
            return districtCodes.length
        for (let parentIndex = 0; parentIndex < parentCodes.length; parentIndex++) {
            let selectedProvince = provinceMetadata[parentCodes[parentIndex]]
            if (selectedProvince)
                count += selectedProvince.districtCount
        }
        return count
    }
    signal mapSelectionChanged(string level, var codes)
    signal schoolSelected(string schoolId)
    signal schoolLocationsBatchSent(int count)

    function scheduleStateSave() {
        if (stateReady && stateStore)
            mapStateTimer.restart()
    }

    function saveState() {
        if (!stateReady || !stateStore)
            return
        stateStore.saveUiState(schoolMode ? "resultsMap" : "selectionMap", JSON.stringify({
            camera: savedCamera,
            style: savedStyle || String(mapStyleSelector.currentValue || "osm"),
            visible: schoolLocationsVisible,
            clustering: schoolClusterCheckBox.checked,
            minutes: travelMinutes.value,
            straight: travelStraightCheckBox.checked,
            road: travelRoadCheckBox.checked,
            transport: travelTransport.currentIndex,
            speed: travelSpeed.value
        }))
    }

    Component.onCompleted: {
        if (!stateStore)
            return
        var state = JSON.parse(stateStore.loadUiState(schoolMode ? "resultsMap" : "selectionMap"))
        if (state.camera && Number.isFinite(state.camera.longitude)
                && Number.isFinite(state.camera.latitude) && Number.isFinite(state.camera.zoom)
                && Math.abs(state.camera.longitude) <= 180 && Math.abs(state.camera.latitude) <= 90
                && state.camera.zoom >= 1 && state.camera.zoom <= 19)
            savedCamera = state.camera
        if (typeof state.style === "string")
            savedStyle = state.style
        if (typeof state.visible === "boolean")
            schoolLocationsVisible = state.visible
        if (typeof state.clustering === "boolean")
            schoolClusterCheckBox.checked = state.clustering
        if (Number.isInteger(state.minutes) && state.minutes >= 1 && state.minutes <= 1440)
            travelMinutes.value = state.minutes
        if (typeof state.straight === "boolean")
            travelStraightCheckBox.checked = state.straight
        if (typeof state.road === "boolean")
            travelRoadCheckBox.checked = state.road
        if (state.transport === 0 || state.transport === 1)
            travelTransport.currentIndex = state.transport
        if (Number.isInteger(state.speed) && state.speed >= 1 && state.speed <= 200)
            travelSpeed.value = state.speed
        stateReady = true
    }
    Timer {
        id: mapStateTimer
        interval: 300
        onTriggered: root.saveState()
    }

    function syncMapView(force) {
        if (!mapReady && !force)
            return
        selectedCodes = selectionCodes.slice()
        mapRequestId++
        webView.runJavaScript(
            "window.setMapView("
                + JSON.stringify(mapLevel) + ","
                + JSON.stringify(parentCodes) + ","
                + JSON.stringify(selectionCodes) + ","
                + mapRequestId + ")"
        )
    }

    function syncSelection() {
        if (!mapReady)
            return
        selectedCodes = selectionCodes.slice()
        webView.runJavaScript(
            "window.setSelectedCodes(" + JSON.stringify(selectionCodes) + ")"
        )
    }

    function clearSelection() {
        selectedCodes = []
        mapSelectionChanged(mapLevel, [])
        syncMapView()
    }

    function appendSchoolLocations(locations) {
        if (!locations || typeof locations.length !== "number"
                || !locations.length)
            return
        schoolPointCount += locations.length
        pendingSchoolBatches.push({locations: locations, offset: 0})
        if (mapReady && !schoolBatchTimer.running)
            schoolBatchTimer.start()
    }

    function flushSchoolLocations() {
        if (!mapReady)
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
            webView.runJavaScript(
                "window.appendSchoolLocations("
                    + JSON.stringify(locations) + ")"
            )
            schoolLocationsBatchSent(locations.length)
        }
        if (pendingSchoolBatches.length)
            schoolBatchTimer.start()
        else
            fitSchoolLocationsIfReady()
    }

    function fitSchoolLocations() {
        if (!schoolPointCount)
            return
        schoolFitPending = true
        if (mapReady && !schoolBatchTimer.running)
            flushSchoolLocations()
    }

    function fitSchoolLocationsIfReady() {
        if (!schoolFitPending || pendingSchoolBatches.length)
            return
        schoolFitPending = false
        webView.runJavaScript("window.fitSchoolFeatures()")
    }

    function focusSchool(longitude, latitude) {
        if (mapReady)
            webView.runJavaScript(
                "window.focusSchool(" + Number(longitude) + ","
                    + Number(latitude) + ")"
            )
    }

    function clearSchoolLocations() {
        schoolBatchTimer.stop()
        pendingSchoolBatches = []
        schoolPointCount = 0
        schoolFitPending = false
        schoolMapBoundsJson = ""
        schoolMapZoom = 0
        if (mapReady)
            webView.runJavaScript("window.clearSchoolLocations()")
    }

    function syncSchoolMode() {
        if (mapReady) {
            webView.runJavaScript(
                "window.setSchoolMode(" + JSON.stringify(schoolMode) + ")"
            )
        }
    }

    function syncSchoolOverlay() {
        if (mapReady)
            webView.runJavaScript(
                "window.setSchoolOverlay(" + JSON.stringify(schoolOverlay) + ")"
            )
    }

    function syncSchoolClustering() {
        if (mapReady)
            webView.runJavaScript("window.setSchoolClustering("
                + JSON.stringify(schoolClusterCheckBox.checked) + ")")
    }

    function syncSchoolsVisible() {
        if (mapReady)
            webView.runJavaScript("window.setSchoolsVisible("
                + JSON.stringify(schoolLocationsVisible) + ")")
    }

    readonly property var offlineStyles: [
        {label: "Offline · Claro", styleKey: "pm-light"},
        {label: "Offline · Oscuro", styleKey: "pm-dark"},
        {label: "Offline · Grises", styleKey: "pm-grayscale"}
    ]

    function selectMapStyle(styleKey) {
        var index = mapStyleSelector.indexOfValue(styleKey)
        if (index < 0)
            return
        mapStyleSelector.currentIndex = index
        savedStyle = ""
        webView.runJavaScript("window.setMapStyle(" + JSON.stringify(styleKey) + ")")
        scheduleStateSave()
    }

    function syncOfflineBasemap() {
        var baseUrl = mapReady && basemapController ? basemapController.baseUrl : ""
        if (!mapReady || baseUrl === appliedBasemapUrl)
            return
        appliedBasemapUrl = baseUrl
        var hasOffline = mapStyleModel.count > baseMapStyleCount
        if (baseUrl && !hasOffline) {
            for (let i = 0; i < offlineStyles.length; ++i)
                mapStyleModel.append(offlineStyles[i])
        } else if (!baseUrl && hasOffline) {
            let wasOffline = String(mapStyleSelector.currentValue).indexOf("pm-") === 0
            mapStyleModel.remove(baseMapStyleCount, offlineStyles.length)
            if (wasOffline)
                selectMapStyle("liberty")
        }
        webView.runJavaScript("window.setOfflineMapBase(" + JSON.stringify(baseUrl) + ")")
        if (baseUrl && savedStyle && mapStyleSelector.indexOfValue(savedStyle) >= 0) {
            selectMapStyle(savedStyle)
            savedStyle = ""
        }
    }

    function syncTravelEnabled() {
        if (mapReady)
            webView.runJavaScript("window.setTravelEnabled("
                + JSON.stringify(travelEnabled) + ")")
        if (!travelEnabled) {
            travelRecalculateTimer.stop()
            selectedSchoolTravelTimer.stop()
            travelPopup.close()
            travelHasOrigin = false
            waitingForTravelOrigin = false
            if (travelController) {
                travelController.invalidate()
                travelController.clearSchoolMetrics()
            }
        }
    }

    function calculateTravel() {
        travelRecalculateTimer.stop()
        if (!travelStraightCheckBox.checked && !travelRoadCheckBox.checked) {
            invalidateTravel()
            return
        }
        var roadReady = travelController.roadGraph.supported
            && travelController.roadGraph.available
            && travelMinutes.value <= travelController.maxRoadAreaMinutes
        travelController.calculate(
            travelLatitude, travelLongitude, travelMinutes.value,
            travelStraightCheckBox.checked
                ? (travelRoadCheckBox.checked && roadReady ? "both" : "straight")
                : "road",
            travelTransport.currentIndex === 0 ? "auto" : "pedestrian",
            travelSpeed.value
        )
    }

    function changeTravelAreas() {
        scheduleTravel()
        scheduleSelectedSchoolTravel()
    }

    function scheduleTravelDistrictSuggestions() {
        if (!autoSuggestTravelDistricts || !mapReady || !travelController
                || !travelEnabled || !travelController.hasArea
                || travelController.busy || travelSuggestionHandled)
            return
        travelSuggestionHandled = true
        travelDistrictSuggestionTimer.restart()
    }

    function requestTravelDistrictSuggestions() {
        if (!autoSuggestTravelDistricts || !mapReady || !travelController
                || !travelController.hasArea || travelController.busy)
            return
        travelSuggestionHandled = true
        findingTravelDistricts = true
        travelError = ""
        webView.runJavaScript(
            "window.suggestDistrictsWithinTravelArea("
                + JSON.stringify(travelStraightCheckBox.checked) + ","
                + JSON.stringify(travelRoadCheckBox.checked) + ")"
        )
    }

    function scheduleTravel() {
        invalidateTravel()
        if (travelController && travelEnabled && travelHasOrigin && visible
                && (travelStraightCheckBox.checked || travelRoadCheckBox.checked))
            travelRecalculateTimer.restart()
    }

    function invalidateTravel() {
        travelRecalculateTimer.stop()
        if (travelController)
            travelController.invalidate()
    }

    function scheduleSelectedSchoolTravel() {
        if (!travelController || !travelEnabled || !travelHasOrigin
                || !selectedSchoolForTravel
                || (!travelStraightCheckBox.checked && !travelRoadCheckBox.checked)) {
            selectedSchoolTravelTimer.stop()
            if (travelController)
                travelController.clearSchoolMetrics()
            return
        }
        travelController.clearSchoolMetrics()
        selectedSchoolTravelTimer.restart()
    }

    function refreshSelectedSchoolTravel() {
        var details = selectedSchoolForTravel
        if (!details || !travelController || !travelEnabled || !travelHasOrigin) {
            if (travelController)
                travelController.clearSchoolMetrics()
            return
        }
        travelController.calculateSchoolDistanceTime(
            String(details.schoolId || ""),
            travelLatitude,
            travelLongitude,
            Number(details.latitud),
            Number(details.longitud),
            travelStraightCheckBox.checked && travelRoadCheckBox.checked ? "both"
                : travelStraightCheckBox.checked ? "straight" : "road",
            travelTransport.currentIndex === 0 ? "auto" : "pedestrian",
            travelSpeed.value
        )
    }

    onMapLevelChanged: syncMapView()
    onParentCodesChanged: syncMapView()
    onSelectionCodesChanged: syncSelection()
    onSchoolModeChanged: {
        syncSchoolMode()
        syncSchoolsVisible()
    }
    onSchoolOverlayChanged: syncSchoolOverlay()
    onSelectedSchoolForTravelChanged: scheduleSelectedSchoolTravel()
    onTravelEnabledChanged: {
        syncTravelEnabled()
        if (!travelEnabled) {
            travelSuggestionHandled = false
            findingTravelDistricts = false
            travelDistrictSuggestionTimer.stop()
        } else
            scheduleTravelDistrictSuggestions()
    }
    onAutoSuggestTravelDistrictsChanged: {
        if (!autoSuggestTravelDistricts) {
            travelSuggestionHandled = false
            findingTravelDistricts = false
            travelDistrictSuggestionTimer.stop()
        } else
            scheduleTravelDistrictSuggestions()
    }
    onTravelControllerChanged: {
        travelRecalculateTimer.stop()
        travelSuggestionHandled = false
        findingTravelDistricts = false
        travelDistrictSuggestionTimer.stop()
        scheduleTravelDistrictSuggestions()
    }
    onTravelRoadGraphAvailableChanged: {
        if (travelRoadCheckBox.checked) {
            scheduleTravel()
            scheduleSelectedSchoolTravel()
        }
    }
    onVisibleChanged: {
        if (!visible) {
            if (fullscreenPopup.visible)
                fullscreenPopup.close()
            invalidateTravel()
            if (travelController)
                travelController.clearSchoolMetrics()
        } else
            scheduleTravel()
    }
    onMapReadyChanged: {
        syncOfflineBasemap()
        syncSchoolMode()
        syncSchoolOverlay()
        syncSchoolsVisible()
        syncSchoolClustering()
        syncTravelEnabled()
        flushSchoolLocations()
        scheduleTravelDistrictSuggestions()
        if (mapReady && stateReady && !cameraRestored) {
            if (savedStyle) {
                if (mapStyleSelector.indexOfValue(savedStyle) >= 0) {
                    selectMapStyle(savedStyle)
                    savedStyle = ""
                } else
                    console.warn("No se pudo restaurar el estilo del mapa: " + savedStyle)
            }
            cameraRestored = true
            if (savedCamera)
                webView.runJavaScript("window.restoreMapCamera(" + JSON.stringify(savedCamera) + ")")
        }
    }

    Connections {
        target: root.basemapController
        function onStateChanged() {
            root.syncOfflineBasemap()
        }
        function onDownloadCompleted() {
            root.syncOfflineBasemap()
            root.selectMapStyle("pm-light")
        }
    }

    Connections {
        target: root.travelController
        function onStateChanged() {
            root.scheduleTravelDistrictSuggestions()
        }
        function onAreaReady(requestId, method, areaJson) {
            var measureId = method === "road-circle"
                || (method === "straight" && travelRoadCheckBox.checked
                    && root.travelController.roadGraph.supported
                    && root.travelController.roadGraph.available
                    && travelMinutes.value <= root.travelController.maxRoadAreaMinutes)
                ? "null" : requestId
            webView.runJavaScript("window.setTravelArea(" + areaJson + "," + measureId
                + "," + JSON.stringify(method) + ")")
        }
        function onAreaCleared() {
            root.findingTravelDistricts = false
            travelDistrictSuggestionTimer.stop()
            webView.runJavaScript("window.setTravelArea(null)")
            webView.runJavaScript("window.setTravelArea(null,null,'road')")
            webView.runJavaScript("window.setTravelArea(null,null,'road-circle')")
        }
    }

    Timer {
        id: schoolBatchTimer
        interval: 50
        repeat: false
        onTriggered: root.flushSchoolLocations()
    }

    Timer {
        id: travelRecalculateTimer
        interval: 300
        repeat: false
        onTriggered: {
            if (root.travelController && root.travelEnabled && root.visible)
                root.calculateTravel()
        }
    }

    Timer {
        id: travelDistrictSuggestionTimer
        interval: 250
        repeat: false
        onTriggered: root.requestTravelDistrictSuggestions()
    }

    Timer {
        id: selectedSchoolTravelTimer
        interval: 100
        repeat: false
        onTriggered: root.refreshSelectedSchoolTravel()
    }

    QtObject {
        id: mapBridge
        objectName: root.schoolMode ? "liveMapBridge" : "mapBridge"

        function initializeMapView() {
            root.syncMapView(true)
        }

        function setSelectionFromWeb(level, codesJson) {
            var codes
            try {
                codes = JSON.parse(codesJson)
            } catch (error) {
                root.loadingError = "La selección del mapa no es válida."
                return
            }
            if (String(level) !== root.mapLevel || !Array.isArray(codes)) {
                root.loadingError = "La selección del mapa no es válida."
                return
            }

            var metadata = root.mapLevel === "department"
                ? root.departmentMetadata
                : root.provinceMetadata
            var uniqueCodes = []
            for (let index = 0; index < codes.length; index++) {
                let code = String(codes[index])
                let knownCode = root.mapLevel === "district"
                    ? root.districtCodes.indexOf(code) >= 0 : Boolean(metadata[code])
                if (!knownCode) {
                    root.loadingError = "El mapa devolvió un código desconocido: "
                        + code + " (nivel " + root.mapLevel + ")."
                    return
                }
                if (uniqueCodes.indexOf(code) < 0)
                    uniqueCodes.push(code)
            }
            root.selectedCodes = uniqueCodes
            root.loadingError = ""
            root.mapSelectionChanged(root.mapLevel, uniqueCodes)
        }

        function selectSchoolFromWeb(schoolId) {
            if ((!root.schoolMode && !root.schoolOverlay)
                    || typeof schoolId !== "string" || !schoolId.length) {
                root.loadingError = "La selección del colegio no es válida."
                return
            }
            root.schoolSelected(schoolId)
        }

        function setTravelOriginFromWeb(latitude, longitude, districtName) {
            root.travelSuggestionHandled = false
            root.findingTravelDistricts = false
            travelDistrictSuggestionTimer.stop()
            root.travelLatitude = Number(latitude)
            root.travelLongitude = Number(longitude)
            root.travelOriginDistrict = String(districtName || "")
            root.travelHasOrigin = true
            root.travelError = ""
            if (root.travelController) {
                root.scheduleTravel()
                root.scheduleSelectedSchoolTravel()
            }
            if (root.waitingForTravelOrigin) {
                root.waitingForTravelOrigin = false
                travelPopup.open()
            }
        }

        function setTravelOriginDistrictFromWeb(districtName) {
            root.travelOriginDistrict = String(districtName || "")
        }

        function reportCamera(longitude, latitude, zoom) {
            if (!root.cameraRestored)
                return
            root.savedCamera = {
                longitude: Number(longitude), latitude: Number(latitude), zoom: Number(zoom)
            }
            root.scheduleStateSave()
        }

        function reportTravelError(message) {
            root.waitingForTravelOrigin = false
            root.findingTravelDistricts = false
            root.travelError = String(message)
            travelPopup.open()
        }

        function reportTravelDistrictSuggestionsFromWeb(suggestionsJson) {
            root.findingTravelDistricts = false
            var rawSuggestions
            try {
                rawSuggestions = JSON.parse(suggestionsJson)
            } catch (error) {
                reportTravelError("La lista de distritos sugeridos no es válida.")
                return
            }
            if (!Array.isArray(rawSuggestions)) {
                reportTravelError("La lista de distritos sugeridos no es válida.")
                return
            }
            var suggestions = []
            for (let index = 0; index < rawSuggestions.length; index++) {
                let suggestion = rawSuggestions[index]
                let code = suggestion ? String(suggestion.code) : ""
                let latitude = suggestion ? Number(suggestion.latitude) : NaN
                let longitude = suggestion ? Number(suggestion.longitude) : NaN
                if (root.districtCodes.indexOf(code) < 0) {
                    reportTravelError(
                        "El área sugirió un código de distrito desconocido: " + code + "."
                    )
                    return
                }
                if (!Number.isFinite(latitude) || !Number.isFinite(longitude)
                        || latitude < -90 || latitude > 90
                        || longitude < -180 || longitude > 180) {
                    reportTravelError(
                        "El distrito " + code + " no tiene un punto representativo válido."
                    )
                    return
                }
                if (!suggestions.some(item => item.code === code))
                    suggestions.push({code, latitude, longitude})
            }
            root.travelError = ""
            travelPopup.close()
            root.districtsSuggested(
                suggestions,
                {
                    originLatitude: root.travelLatitude,
                    originLongitude: root.travelLongitude,
                    transport: travelTransport.currentIndex === 0
                        ? "auto" : "pedestrian",
                    speed: travelSpeed.value
                },
                root.travelController
            )
        }

        function reportTravelAreaRendered(requestId, seconds, error) {
            if (root.travelController)
                root.travelController.reportAreaRendering(Number(requestId), Number(seconds), String(error))
        }

        function reportMapReady(level, count, requestId, zoom, boundsJson, minZoom) {
            if (Number(requestId) !== root.mapRequestId
                    || String(level) !== root.mapLevel)
                return
            if (Number(count) <= 0
                    || Number(count) > root.expectedFeatureCount) {
                root.loadingError = "La capa geográfica está incompleta o no es válida."
                return
            }
            root.renderedFeatureCount = Number(count)
            root.mapZoom = Number(zoom)
            root.mapBoundsJson = String(boundsJson)
            root.mapMinimumZoom = Number(minZoom)
            root.loadingError = ""
            root.mapReady = true
        }

        function reportMapProgress(level, count, requestId) {
            if (Number(requestId) !== root.mapRequestId
                    || String(level) !== root.mapLevel)
                return
            if (Number(count) < 0
                    || Number(count) > root.expectedFeatureCount) {
                root.loadingError = "El progreso de la capa geográfica no es válido."
                return
            }
            root.renderedFeatureCount = Number(count)
        }

        function reportMapError(message) {
            root.mapReady = false
            root.loadingError = "No se pudo cargar el mapa: " + String(message)
        }

        function reportSchoolMapView(boundsJson, zoom) {
            if (!root.schoolMode)
                return
            var bounds
            try {
                bounds = JSON.parse(boundsJson)
            } catch (error) {
                root.loadingError = "La vista de colegios no es válida."
                return
            }
            if (!Array.isArray(bounds) || bounds.length !== 2
                    || !Number.isFinite(Number(zoom))) {
                root.loadingError = "La vista de colegios no es válida."
                return
            }
            root.schoolMapBoundsJson = JSON.stringify(bounds)
            root.schoolMapZoom = Number(zoom)
        }
    }

    WebChannel {
        id: districtChannel
        Component.onCompleted: registerObject("mapBridge", mapBridge)
    }

    WebEngineProfilePrototype {
        id: mapProfilePrototype
        storageName: root.schoolMode
            ? "eduescale-live-map" : "eduescale-map"
        httpCacheType: WebEngineProfile.DiskHttpCache
    }

    Popup {
        id: fullscreenPopup
        objectName: root.schoolMode ? "liveMapFullscreenPopup" : "selectionMapFullscreenPopup"
        parent: Overlay.overlay
        x: 0
        y: 0
        width: parent ? parent.width : 0
        height: parent ? parent.height : 0
        padding: 0
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape
        contentItem: Item {}
        background: Rectangle { color: EduStyle.Style.subtleSurfaceColor }
        onVisibleChanged: if (root.mapReady) mapResizeTimer.restart()
    }

    Timer {
        id: mapResizeTimer
        interval: 50
        onTriggered: if (root.mapReady) webView.runJavaScript("window.resizeMap()")
    }

    Item {
        id: mapSurface
        objectName: root.schoolMode ? "liveMapSurface" : "selectionMapSurface"
        parent: fullscreenPopup.visible ? fullscreenPopup.contentItem : root
        anchors.fill: parent
        enabled: root.enabled
        onWidthChanged: if (root.maximized) mapResizeTimer.restart()
        onHeightChanged: if (root.maximized) mapResizeTimer.restart()

        WebEngineView {
            id: webView
            objectName: root.schoolMode
                ? "liveSchoolsMapWebView" : "districtMapWebView"
            anchors.fill: parent
            anchors.margins: 1
            webChannel: districtChannel
            settings.localContentCanAccessFileUrls: true
            settings.localContentCanAccessRemoteUrls: true

            onLoadingChanged: function(loadRequest) {
                if (loadRequest.status === WebEngineView.LoadStartedStatus) {
                    root.mapReady = false
                    root.cameraRestored = false
                } else if (loadRequest.status === WebEngineView.LoadFailedStatus) {
                    root.mapReady = false
                    root.loadingError = "No se pudo abrir el mapa local."
                }
            }
        }

        Component.onCompleted: {
            const profile = mapProfilePrototype.instance()
            if (!profile) {
                root.loadingError = "No se pudo crear el perfil del mapa."
                return
            }
            profile.httpUserAgent =
                "EduEscaleDesktop/1.0 (+https://github.com/2025je/eduescale)"
            webView.profile = profile
            if (root.basemapController)
                root.basemapController.installOn(profile)
            webView.url = Qt.resolvedUrl("qrc:/eduescale/gui/assets/maplibre/map.html")
        }

        StyledButton {
            id: maximizeButton
            objectName: root.schoolMode ? "liveMapMaximizeButton" : "selectionMapMaximizeButton"
            anchors.top: parent.top
            anchors.right: parent.right
            anchors.margins: 12
            z: 4
            enabled: root.mapReady
            text: mapSurface.width < 420
                ? "" : root.maximized ? "Restaurar mapa" : "Maximizar mapa"
            iconName: root.maximized ? "close_fullscreen" : "open_in_full"
            variant: "map"
            implicitHeight: 48
            width: mapSurface.width < 420 ? 48 : implicitWidth
            Accessible.name: root.maximized ? "Restaurar mapa" : "Maximizar mapa"
            onClicked: {
                if (root.maximized)
                    fullscreenPopup.close()
                else
                    fullscreenPopup.open()
            }
        }

        Item {
            id: placeSearch
            property var results: []
            anchors.top: parent.top
            anchors.left: controlPanelToggle.right
            anchors.leftMargin: 8
            anchors.topMargin: 12
            width: Math.max(0, Math.min(
                320, maximizeButton.x - x - 8))
            height: EduStyle.Style.mapStyleSelectorHeight
            visible: width >= 160
            z: 5

            function runSearch() {
                var query = placeSearchField.text
                if (!root.mapReady || !query.trim().length) {
                    results = []
                    return
                }
                webView.runJavaScript(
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
                webView.runJavaScript(
                    "window.focusPlace(" + JSON.stringify(place.level) + ","
                        + JSON.stringify(place.code) + ")"
                )
                placeSearchField.text = place.label
                results = []
                placeSearchField.focus = false
            }

            function clear() {
                placeSearchField.text = ""
                results = []
                if (root.mapReady)
                    webView.runJavaScript("window.clearPlaceHighlight()")
            }

            StyledTextField {
                id: placeSearchField
                objectName: root.schoolMode ? "liveMapPlaceSearch" : "mapPlaceSearch"
                anchors.fill: parent
                enabled: root.mapReady
                placeholderText: "Buscar departamento, provincia o distrito"
                rightPadding: clearSearchButton.visible ? 36 : 8
                Accessible.name: "Buscar lugar en el mapa"
                onTextChanged: if (activeFocus) placeSearch.runSearch()
                Keys.onEscapePressed: function(event) {
                    if (text.length === 0) {
                        event.accepted = false
                        return
                    }
                    placeSearch.clear()
                }
                Keys.onReturnPressed: {
                    if (placeSearch.results.length)
                        placeSearch.choose(placeSearch.results[0])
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
                    onClicked: placeSearch.clear()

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
                visible: placeSearch.results.length > 0 && placeSearchField.activeFocus
                radius: EduStyle.Style.controlRadius
                color: EduStyle.Style.surfaceColor
                border.color: EduStyle.Style.borderColor

                ListView {
                    id: resultsList
                    anchors.fill: parent
                    anchors.margins: 1
                    clip: true
                    model: placeSearch.results
                    delegate: ItemDelegate {
                        required property var modelData
                        width: resultsList.width
                        text: modelData.label + "\n" + modelData.subtitle
                        font.pixelSize: EduStyle.Style.bodyFontSize
                        Accessible.name: modelData.label + ", " + modelData.subtitle
                        onClicked: placeSearch.choose(modelData)
                    }
                }
            }
        }

        StyledButton {
            id: controlPanelToggle
            objectName: "mapControlPanelToggle"
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.margins: 12
            z: 5
            text: mapSurface.width < 640 ? "" : "Controles"
            iconName: "view_list"
            variant: "map"
            implicitHeight: EduStyle.Style.mapStyleSelectorHeight
            width: mapSurface.width < 640 ? implicitHeight : implicitWidth
            Accessible.name: root.controlsExpanded
                ? "Ocultar controles del mapa" : "Mostrar controles del mapa"
            onClicked: root.controlsExpanded = !root.controlsExpanded
        }

        Rectangle {
            id: controlPanel
            objectName: "mapControlPanel"
            anchors.top: controlPanelToggle.bottom
            anchors.left: parent.left
            anchors.leftMargin: 12
            anchors.topMargin: 8
            width: Math.min(mapSurface.width - 24, 300)
            height: Math.min(
                panelColumn.implicitHeight + 20, mapSurface.height - y - 12)
            radius: EduStyle.Style.cardRadius
            color: EduStyle.Style.surfaceColor
            border.color: EduStyle.Style.borderColor
            visible: root.controlsExpanded
            clip: true
            z: 4

            Flickable {
                anchors.fill: parent
                anchors.margins: 10
                contentWidth: width
                contentHeight: panelColumn.implicitHeight
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}

            ColumnLayout {
                id: panelColumn
                width: parent.width
                spacing: 8

                ColumnLayout {
                    objectName: "mapControlBaseSection"
                    Layout.fillWidth: true
                    spacing: 6

                    Label {
                        text: "Mapa base"
                        font.bold: true
                        color: EduStyle.Style.mutedTextColor
                    }

                    StyledComboBox {
                        id: mapStyleSelector
                        objectName: root.schoolMode
                            ? "liveMapStyleSelector" : "mapStyleSelector"
                        Layout.fillWidth: true
                        implicitHeight: EduStyle.Style.mapStyleSelectorHeight
                        enabled: root.mapReady
                        textRole: "label"
                        valueRole: "styleKey"
                        model: ListModel {
                            id: mapStyleModel
                            ListElement { label: "Estándar OSM"; styleKey: "osm" }
                            ListElement { label: "Liberty"; styleKey: "liberty" }
                            ListElement { label: "Bright"; styleKey: "bright" }
                            ListElement { label: "Positron"; styleKey: "positron" }
                            ListElement { label: "Dark"; styleKey: "dark" }
                            ListElement { label: "Fiord"; styleKey: "fiord" }
                            ListElement { label: "Topográfico"; styleKey: "topographic" }
                            ListElement { label: "Satélite"; styleKey: "satellite" }
                        }
                        onActivated: function(index) {
                            root.savedStyle = ""
                            root.scheduleStateSave()
                            webView.runJavaScript(
                                "window.setMapStyle("
                                    + JSON.stringify(model.get(index).styleKey) + ")"
                            )
                        }
                    }

                    StyledButton {
                        id: offlineMapButton
                        objectName: root.schoolMode
                            ? "liveOfflineMapButton" : "selectionOfflineMapButton"
                        Layout.fillWidth: true
                        visible: root.basemapController !== null
                        enabled: root.mapReady
                        text: "Mapa offline"
                        iconName: "download"
                        variant: "map"
                        implicitHeight: EduStyle.Style.mapStyleSelectorHeight
                        Accessible.name: "Mapa offline"
                        onClicked: offlineMapPopup.open()
                    }
                }

                ColumnLayout {
                    id: schoolOptions
                    objectName: "mapControlSchoolsSection"
                    Layout.fillWidth: true
                    spacing: 2
                    visible: root.schoolMode || root.schoolOverlayControl

                    Label {
                        text: "Colegios"
                        font.bold: true
                        color: EduStyle.Style.mutedTextColor
                    }

                    StyledCheckBox {
                        id: schoolVisibilityCheckBox
                        objectName: root.schoolMode
                            ? "liveSchoolVisibilityCheckBox" : "offlineSchoolVisibilityCheckBox"
                        Layout.fillWidth: true
                        checked: root.schoolLocationsVisible
                        enabled: root.mapReady
                        text: root.schoolMode
                            ? "Mostrar colegios" : "Mostrar colegios de la base offline"
                        Accessible.name: text
                        onCheckedChanged: {
                            root.schoolLocationsVisible = checked
                            root.scheduleStateSave()
                            root.syncSchoolsVisible()
                            if (root.schoolOverlayControl)
                                root.offlineSchoolVisibilityChanged(checked)
                        }
                    }

                    StyledCheckBox {
                        id: schoolClusterCheckBox
                        objectName: root.schoolMode
                            ? "liveSchoolClusterCheckBox" : "selectionSchoolClusterCheckBox"
                        Layout.fillWidth: true
                        checked: false
                        enabled: root.mapReady && root.schoolLocationsVisible
                        text: "Agrupar colegios"
                        Accessible.name: text
                        onCheckedChanged: {
                            root.syncSchoolClustering()
                            root.scheduleStateSave()
                        }
                    }
                }

                ColumnLayout {
                    objectName: "mapControlTravelSection"
                    Layout.fillWidth: true
                    spacing: 6
                    visible: root.travelEnabled

                    Label {
                        text: "Tiempo de viaje"
                        font.bold: true
                        color: EduStyle.Style.mutedTextColor
                    }

                    StyledButton {
                        id: travelButton
                        objectName: root.schoolMode
                            ? "liveTravelButton" : "selectionTravelButton"
                        Layout.fillWidth: true
                        enabled: root.mapReady
                        text: "Configurar tiempo de viaje"
                        iconName: "schedule"
                        variant: "map"
                        implicitHeight: EduStyle.Style.mapStyleSelectorHeight
                        onClicked: travelPopup.open()
                    }

                    Label {
                        Layout.fillWidth: true
                        visible: root.waitingForTravelOrigin
                        wrapMode: Text.WordWrap
                        text: "Haz clic en el mapa para elegir el origen."
                        color: EduStyle.Style.textColor
                    }
                }

                Item { Layout.fillHeight: true }
            }
            }
        }

        Popup {
            id: offlineMapPopup
            objectName: root.schoolMode ? "liveOfflineMapPopup" : "selectionOfflineMapPopup"
            x: mapSurface.width >= controlPanel.width + 12 + 8 + width + 12
                ? controlPanel.x + controlPanel.width + 8 : 12
            y: controlPanelToggle.y + controlPanelToggle.height + 8
            width: Math.min(380, mapSurface.width - 24)
            padding: 12
            closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
            background: Rectangle {
                radius: EduStyle.Style.cardRadius
                color: EduStyle.Style.surfaceColor
                border.color: EduStyle.Style.borderColor
            }
            contentItem: ColumnLayout {
                spacing: 8
                Label {
                    text: "Mapa offline de Perú"
                    font.bold: true
                    Layout.fillWidth: true
                }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: "Descarga el mapa base de Perú (Protomaps / OpenStreetMap) en un solo archivo para usarlo sin internet. Aparecerán los estilos «Offline». OSM, Liberty, Topográfico y Satélite siguen requiriendo conexión."
                }
                RowLayout {
                    Layout.fillWidth: true
                    visible: root.basemapController !== null && !root.basemapController.busy
                    Label {
                        text: "Zoom máximo"
                        Layout.fillWidth: true
                    }
                    SpinBox {
                        id: offlineMaxZoom
                        objectName: "offlineMapMaxZoomSpinBox"
                        from: root.basemapController ? root.basemapController.minMaxZoom : 4
                        to: root.basemapController ? root.basemapController.maxMaxZoom : 14
                        value: root.basemapController ? root.basemapController.defaultMaxZoom : 10
                        editable: true
                    }
                }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    visible: root.basemapController !== null && !root.basemapController.busy
                    text: "Tamaño aproximado: zoom 8 ≈ 5 MB, 10 ≈ 25 MB, 12 ≈ 110 MB, 14 ≈ 450 MB. Por encima del zoom elegido el mapa solo se amplía."
                }
                StyledButton {
                    objectName: "downloadOfflineMapButton"
                    Layout.fillWidth: true
                    visible: root.basemapController !== null
                    enabled: root.basemapController !== null && !root.basemapController.busy
                    text: root.basemapController && root.basemapController.busy
                        ? "Descargando mapa..."
                        : root.basemapController && root.basemapController.available
                            ? "Descargar de nuevo con este zoom" : "Descargar mapa de Perú"
                    onClicked: root.basemapController.download(offlineMaxZoom.value)
                }
                StyledButton {
                    objectName: "cancelOfflineMapDownloadButton"
                    Layout.fillWidth: true
                    visible: root.basemapController !== null && root.basemapController.busy
                    text: "Cancelar descarga"
                    onClicked: root.basemapController.cancel()
                }
                ProgressBar {
                    Layout.fillWidth: true
                    visible: root.basemapController !== null && root.basemapController.busy
                    indeterminate: root.basemapController !== null && root.basemapController.indeterminate
                    value: root.basemapController ? root.basemapController.progress : 0
                }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    visible: root.basemapController !== null && root.basemapController.error.length > 0
                    text: root.basemapController ? root.basemapController.error : ""
                    color: EduStyle.Style.dangerColor
                }
            }
        }

        Popup {
            id: travelPopup
            objectName: "travelTimePopup"
            x: mapSurface.width >= controlPanel.width + 12 + 8 + width + 12
                ? controlPanel.x + controlPanel.width + 8 : 12
            y: controlPanelToggle.y + controlPanelToggle.height + 8
            width: Math.min(380, mapSurface.width - 24)
            height: Math.min(520, mapSurface.height - y - 8)
            padding: 10
            clip: true
            closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
            background: Rectangle {
                radius: EduStyle.Style.cardRadius
                color: EduStyle.Style.surfaceColor
                border.color: EduStyle.Style.borderColor
            }
            contentItem: ScrollView {
                clip: true
                contentWidth: availableWidth
                ColumnLayout {
                    width: parent.width
                    spacing: 8
                        Label {
                            text: "Área de alcance por tiempo"
                            font.bold: true
                            Layout.fillWidth: true
                        }
                        Label {
                            visible: root.schoolMode
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            text: "Se consideran solo los colegios de esta búsqueda."
                        }
                        Label {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            text: root.travelHasOrigin
                                ? "Origen: "
                                    + (root.travelOriginDistrict
                                        ? root.travelOriginDistrict + " · " : "")
                                    + root.travelLatitude.toFixed(5) + ", "
                                    + root.travelLongitude.toFixed(5) + ". Arrastra el marcador para moverlo."
                                : "Selecciona un distrito o elige un punto de partida."
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            StyledButton {
                                objectName: "pickTravelPointButton"
                                Layout.fillWidth: true
                                text: "Elegir punto"
                                onClicked: {
                                    root.waitingForTravelOrigin = true
                                    webView.runJavaScript("window.pickTravelOrigin('point')")
                                    travelPopup.close()
                                }
                            }
                            StyledButton {
                                objectName: "pickTravelDistrictButton"
                                Layout.fillWidth: true
                                text: "Elegir distrito"
                                onClicked: {
                                    root.waitingForTravelOrigin = true
                                    root.travelError = "Haz clic dentro de un distrito."
                                    webView.runJavaScript("window.pickTravelOrigin('district')")
                                    travelPopup.close()
                                }
                            }
                        }
                        Label { text: "Tiempo máximo (minutos)" }
                        SpinBox {
                            id: travelMinutes
                            objectName: "travelMinutes"
                            from: 1
                            to: 1440
                            value: 60
                            editable: true
                            onValueChanged: {
                                root.scheduleTravel()
                                root.scheduleStateSave()
                            }
                        }
                        Label { text: "Áreas que se mostrarán" }
                        StyledCheckBox {
                            id: travelStraightCheckBox
                            objectName: "travelStraightCheckBox"
                            text: "Línea recta (rojo)"
                            checked: true
                            onClicked: {
                                root.changeTravelAreas()
                                root.scheduleStateSave()
                            }
                        }
                        StyledCheckBox {
                            id: travelRoadCheckBox
                            objectName: "travelRoadCheckBox"
                            text: "Por carretera (azul)"
                            checked: true
                            onClicked: {
                                root.changeTravelAreas()
                                root.scheduleStateSave()
                            }
                        }
                        Label { text: "Medio de transporte" }
                        StyledComboBox {
                            id: travelTransport
                            objectName: "travelTransport"
                            Layout.fillWidth: true
                            model: ["Automóvil", "A pie"]
                            onCurrentIndexChanged: {
                                travelSpeed.value = currentIndex === 0 ? 40 : 5
                                root.scheduleTravel()
                                root.scheduleSelectedSchoolTravel()
                                root.scheduleStateSave()
                            }
                        }
                        Label {
                            visible: travelStraightCheckBox.checked
                            text: "Velocidad estimada (km/h)"
                        }
                        SpinBox {
                            id: travelSpeed
                            objectName: "travelSpeed"
                            visible: travelStraightCheckBox.checked
                            from: 1
                            to: 200
                            value: 40
                            editable: true
                            onValueChanged: {
                                root.scheduleTravel()
                                root.scheduleSelectedSchoolTravel()
                                root.scheduleStateSave()
                            }
                        }
                        Label {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            text: "La línea recta no sigue calles ni obstáculos. El círculo morado marca la distancia al punto más lejano del área por carretera. El área por carretera es aproximada, hasta 120 minutos, sin tráfico en tiempo real ni accesos a la red vial."
                        }
                        Label {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            visible: travelRoadCheckBox.checked && root.travelController
                                && !root.travelController.roadGraph.supported
                            text: "El área por carretera requiere Python 3.12 o superior."
                        }
                        Label {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            visible: travelRoadCheckBox.checked && root.travelController
                                && root.travelController.roadGraph.supported
                                && !root.travelController.roadGraph.available
                            text: "Descarga la red vial para mostrar el área por carretera."
                        }
                        Label {
                            objectName: "travelRoadTimeWarning"
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            visible: travelRoadCheckBox.checked && root.travelController
                                && travelMinutes.value > root.travelController.maxRoadAreaMinutes
                            text: root.travelController
                                ? "El área por carretera admite como máximo "
                                    + root.travelController.maxRoadAreaMinutes + " minutos."
                                : ""
                        }
                        StyledButton {
                            objectName: "downloadRoadGraphButton"
                            Layout.fillWidth: true
                            visible: travelRoadCheckBox.checked && root.travelController
                                && root.travelController.roadGraph.supported
                                && !root.travelController.roadGraph.available
                            enabled: root.travelController != null
                                && !root.travelController.roadGraph.busy
                            text: root.travelController && root.travelController.roadGraph.busy
                                ? "Descargando red vial..." : "Descargar red vial de Perú (~425 MiB)"
                            onClicked: root.travelController.roadGraph.download()
                        }
                        ProgressBar {
                            Layout.fillWidth: true
                            visible: root.travelController && root.travelController.roadGraph.busy
                            value: root.travelController ? root.travelController.roadGraph.progress : 0
                        }
                        Label {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            visible: root.travelController && root.travelController.roadGraph.error.length > 0
                            text: root.travelController ? root.travelController.roadGraph.error : ""
                            color: EduStyle.Style.dangerColor
                        }
                        Label {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            text: root.travelError.length ? root.travelError
                                : root.travelController ? root.travelController.status : ""
                        }
                        StyledProgressBar {
                            objectName: "travelProgress"
                            Layout.fillWidth: true
                            visible: root.travelController && root.travelController.busy
                            indeterminate: true
                            Accessible.name: "Progreso del cálculo del área de alcance"
                        }
                        Label {
                            objectName: "travelTimingDiagnostics"
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            visible: root.travelController && root.travelController.hasArea
                                && root.travelController.timings.preparation !== undefined
                            text: {
                                if (!visible)
                                    return ""
                                var t = root.travelController.timings
                                var drawing = t.renderError !== undefined
                                    ? "No disponible: " + t.renderError
                                    : t.rendering !== undefined
                                        ? t.rendering.toFixed(2) + " s"
                                        : "Pendiente"
                                return "Diagnóstico: espera " + t.queue.toFixed(2)
                                    + " s · preparación del motor " + t.preparation.toFixed(2)
                                    + " s · cálculo del área " + t.calculation.toFixed(2)
                                    + " s · serialización " + t.serialization.toFixed(2)
                                    + " s · dibujo " + drawing
                                    + ". La lectura de la red también puede ocurrir durante el cálculo."
                            }
                        }
                        StyledButton {
                            objectName: "suggestTravelDistrictsButton"
                            Layout.fillWidth: true
                            visible: root.autoSuggestTravelDistricts
                                && root.travelController && root.travelController.hasArea
                            enabled: root.travelController
                                && !root.travelController.busy
                                && !root.findingTravelDistricts
                            text: root.findingTravelDistricts
                                ? "Identificando distritos..." : "Elegir distritos dentro del área"
                            onClicked: root.requestTravelDistrictSuggestions()
                        }
                        StyledButton {
                            Layout.fillWidth: true
                            visible: root.travelController && (root.travelController.hasArea
                                || travelRecalculateTimer.running)
                            text: "Quitar área de alcance"
                            onClicked: root.invalidateTravel()
                        }
                }
            }
        }

        Timer {
            interval: 30000
            running: webView.loadProgress === 100 && !root.mapReady
                && !root.loadingError
            repeat: false

            onTriggered: {
                if (!root.mapReady && !root.loadingError)
                    root.loadingError = "El mapa tardó demasiado en cargar."
            }
        }

        Label {
            anchors.centerIn: parent
            width: parent.width - 32
            visible: !root.mapReady && !root.loadingError.length
            text: root.renderedFeatureCount > 0
                ? "Cargando distritos... " + root.renderedFeatureCount
                    + " de " + root.expectedFeatureCount
                : "Cargando mapa..."
            color: EduStyle.Style.mutedTextColor
            horizontalAlignment: Text.AlignHCenter
        }

        Label {
            anchors.centerIn: parent
            width: parent.width - 32
            visible: root.loadingError.length > 0
            text: root.loadingError
            color: EduStyle.Style.dangerColor
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
        }
    }
}
