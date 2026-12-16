pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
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
    property QtObject mapStyleSelector: mapStyleState
    property alias schoolClusterCheckBox: schoolClusterState
    property alias travelMinutes: travelMinutesState
    property alias travelStraightCheckBox: travelStraightState
    property alias travelRoadCheckBox: travelRoadState
    property alias travelBandsCheckBox: travelBandsState
    property alias travelTransport: travelTransportState
    property alias travelSpeed: travelSpeedState
    property bool suggestionsAlert: false
    property int suggestionsCount: 0
    signal suggestionsRequested()
    property bool offlineSchoolLimitExceeded: false
    property var travelController: null
    property var basemapController: null
    readonly property bool offlineMode: basemapController && basemapController.offlineMode
    property var stateStore: null
    property bool stateReady: false
    property bool cameraRestored: false
    property var savedCamera: null
    property string savedStyle: ""
    property string appliedBasemapUrl: ""
    readonly property int baseMapStyleCount: 8
    property bool travelEnabled: false
    property bool fullscreenContinueVisible: false
    property bool controlsExpanded: true
    property bool autoSuggestTravelDistricts: false
    property bool travelSuggestionHandled: false
    property bool findingTravelDistricts: false
    property bool travelHasOrigin: false
    property bool travelBandsReady: false
    property int pendingBandsRenderId: -1
    property real travelLatitude: 0
    property real travelLongitude: 0
    property string travelOriginDistrict: ""
    property string travelOriginCriterion: ""
    readonly property string exportTransport: travelTransport.currentIndex === 0 ? "auto" : "pedestrian"
    property int travelOriginRevision: 0
    property bool waitingForTravelOrigin: false
    property bool shortcutOriginSelection: false
    property string travelError: ""
    property var selectedSchoolForTravel: null
    readonly property bool travelStraightEnabled: travelStraightCheckBox.checked
    readonly property bool travelRoadEnabled: travelRoadCheckBox.checked
    readonly property bool travelRoadGraphAvailable: !!travelController
        && travelController.roadGraph.available
    readonly property alias mapSurfaceItem: mapSurface
    readonly property bool maximized: fullscreenPopup.visible
    property alias pendingSchoolBatches: schoolLayer.pendingSchoolBatches
    property alias schoolPointIds: schoolLayer.schoolPointIds
    readonly property alias maxSchoolLocationsPerUpdate: schoolLayer.maxSchoolLocationsPerUpdate
    property alias schoolPointCount: schoolLayer.schoolPointCount
    property alias schoolFitPending: schoolLayer.schoolFitPending
    property alias schoolMapBoundsJson: schoolLayer.schoolMapBoundsJson
    property alias schoolMapZoom: schoolLayer.schoolMapZoom
    property var parentCodes: []
    property var selectionCodes: []
    property var selectedCodes: []
    property string loadingError: ""
    property bool mapReady: false
    property bool webViewRequested: false
    readonly property var webView: webViewLoader.item
    property int mapRequestId: 0
    property int mapLoadTimingId: 0
    property int renderedFeatureCount: 0
    property real mapZoom: 0
    property bool cursorValid: false
    property real liveZoom: -1
    property real mapBearing: 0
    function zoomBy(delta) {
        if (root.mapReady)
            root.webView.runJavaScript("window.zoomMapBy(" + Number(delta) + ")")
    }
    function resetBearing() {
        if (root.mapReady)
            root.webView.runJavaScript("window.resetMapBearing()")
    }
    function setBearing(bearing) {
        if (root.mapReady)
            root.webView.runJavaScript("window.setMapBearing(" + Number(bearing) + ")")
    }
    function rotateBy(delta) {
        if (root.mapReady)
            root.webView.runJavaScript("window.rotateMapBy(" + Number(delta) + ")")
    }
    property bool measuring: false
    property real measureMeters: 0
    property int measurePoints: 0
    function setMeasuring(active) {
        measuring = active
        if (root.mapReady)
            root.webView.runJavaScript("window.setMeasureMode(" + Boolean(active) + ")")
    }
    function toggleMeasure() { setMeasuring(!measuring) }
    function clearMeasure() {
        if (root.mapReady)
            root.webView.runJavaScript("window.clearMeasure()")
    }
    function undoMeasurePoint() {
        if (root.mapReady)
            root.webView.runJavaScript("window.undoMeasurePoint()")
    }
    function startMeasureAt(longitude, latitude) {
        setMeasuring(true)
        if (root.mapReady)
            root.webView.runJavaScript(
                "window.addMeasurePoint(" + Number(longitude) + "," + Number(latitude) + ")")
    }
    function centerAt(longitude, latitude) {
        if (root.mapReady)
            root.webView.runJavaScript(
                "window.centerMapAt(" + Number(longitude) + "," + Number(latitude) + ")")
    }
    function setTravelOriginAt(longitude, latitude) {
        if (root.mapReady && root.travelEnabled)
            root.webView.runJavaScript(
                "window.setTravelOriginAt(" + Number(longitude) + "," + Number(latitude) + ")")
    }
    function selectTravelDistrict(shortcut) {
        if (!mapReady || !travelEnabled)
            return
        if (measuring)
            setMeasuring(false)
        shortcutOriginSelection = shortcut
        waitingForTravelOrigin = true
        travelError = "Haz clic dentro de un distrito."
        webView.runJavaScript("window.pickTravelOrigin('district')")
    }
    function cancelTravelDistrictSelection() {
        if (!mapReady)
            return
        waitingForTravelOrigin = false
        shortcutOriginSelection = false
        travelError = ""
        webView.runJavaScript("window.pickTravelOrigin('')")
    }
    property real cursorLatitude: 0
    property real cursorLongitude: 0
    property string cursorArea: ""
    property string cursorSchool: ""
    property string mapBoundsJson: ""
    property real mapMinimumZoom: 0
    readonly property int featureCount: districtCodes.length
    signal districtsSuggested(var suggestions, var parameters, var controller)
    signal fullscreenContinueRequested()
    signal offlineSchoolVisibilityChanged(bool visible)
    signal offlineSchoolViewportChanged(real west, real south, real east, real north)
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

    function scheduleStateSave() { mapState.scheduleStateSave() }
    function saveState() { mapState.saveState() }

    Component.onCompleted: {
        mapState.restoreState()
        if (visible)
            ensureWebView()
    }
    function ensureWebView() { webViewRequested = true }
    function isKnownDistrict(code) {
        if (stateStore && typeof stateStore.mapDistrictProperties === "function")
            return Boolean(stateStore.mapDistrictProperties(code))
        return districtCodes.indexOf(code) >= 0
    }
    MapStyleState {
        id: mapStyleState
        map: root
    }

    Shortcut {
        objectName: "mapFocusSearchShortcut"
        sequences: [StandardKey.Find]
        enabled: root.visible && root.mapReady
        onActivated: placeSearch.focusSearch()
    }

    Shortcut {
        objectName: "mapZoomInShortcut"
        sequences: ["+", "="]
        enabled: root.visible && root.mapReady
        onActivated: root.zoomBy(1)
    }

    Shortcut {
        objectName: "mapZoomOutShortcut"
        sequence: "-"
        enabled: root.visible && root.mapReady
        onActivated: root.zoomBy(-1)
    }

    Shortcut {
        objectName: "mapNorthShortcut"
        sequence: "N"
        enabled: root.visible && root.mapReady
        onActivated: root.resetBearing()
    }

    Shortcut {
        sequence: "Shift+Left"
        enabled: root.visible && root.mapReady
        onActivated: root.rotateBy(-15)
    }

    Shortcut {
        sequence: "Shift+Right"
        enabled: root.visible && root.mapReady
        onActivated: root.rotateBy(15)
    }

    Shortcut {
        objectName: "mapMeasureShortcut"
        sequence: "M"
        enabled: root.visible && root.mapReady
        onActivated: root.toggleMeasure()
    }

    Shortcut {
        sequence: "Escape"
        enabled: root.visible && root.measuring
        onActivated: root.setMeasuring(false)
    }

    Shortcut {
        objectName: "mapResetViewShortcut"
        sequence: "Ctrl+0"
        enabled: root.visible && root.mapReady
        onActivated: root.syncMapView(true)
    }

    MapStateManager {
        id: mapState
        map: root
        styleSelector: root.mapStyleSelector
        clusterControl: root.schoolClusterCheckBox
        minutesControl: root.travelMinutes
        straightControl: root.travelStraightCheckBox
        roadControl: root.travelRoadCheckBox
        bandsControl: root.travelBandsCheckBox
        transportControl: root.travelTransport
        speedControl: root.travelSpeed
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

    MapLayerStyles {
        id: mapLayerStyles
        map: root
        mapView: root.webView
    }

    readonly property var layerManager: stateStore ? stateStore.layerManager : null

    function applySchoolsVisible() {
        if (!layerManager || schoolLocationsVisible === layerManager.schoolsVisible)
            return
        schoolLocationsVisible = layerManager.schoolsVisible
        scheduleStateSave()
        syncSchoolsVisible()
        if (schoolOverlayControl)
            offlineSchoolVisibilityChanged(schoolLocationsVisible)
    }

    Connections {
        target: root.layerManager
        function onSchoolsVisibleChanged() { root.applySchoolsVisible() }
        function onScriptReady(script) {
            if (root.mapReady)
                root.webView.runJavaScript(script)
        }
    }

    onTravelHasOriginChanged: mapLayerStyles.syncRoute()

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
        if (mapReady)
            webView.runJavaScript("window.setSelectedCodes([])")
    }

    function districtName(code) {
        const properties = stateStore && typeof stateStore.mapDistrictProperties === "function"
            ? stateStore.mapDistrictProperties(String(code)) : null
        return properties
            ? properties.district + " · " + properties.province + " · " + properties.department
            : String(code)
    }

    // Edita la selección desde la capa «Distritos seleccionados».
    function setDistrictSelection(codes) {
        selectedCodes = codes
        mapSelectionChanged("district", codes)
        if (mapReady)
            webView.runJavaScript("window.setSelectedCodes(" + JSON.stringify(codes) + ")")
    }

    function addSelectedDistrict(code) {
        if (selectedCodes.indexOf(code) < 0)
            setDistrictSelection(selectedCodes.concat([code]))
    }

    function removeSelectedDistrict(code) {
        setDistrictSelection(selectedCodes.filter(item => item !== code))
    }

    function appendSchoolLocations(locations) { schoolLayer.appendSchoolLocations(locations) }
    function flushSchoolLocations() { schoolLayer.flushSchoolLocations() }
    function fitSchoolLocations() { schoolLayer.fitSchoolLocations() }
    function fitSchoolLocationsIfReady() { schoolLayer.fitSchoolLocationsIfReady() }
    function focusSchool(longitude, latitude) { schoolLayer.focusSchool(longitude, latitude) }
    function clearSchoolLocations() { schoolLayer.clearSchoolLocations() }
    function removeSchoolLocations(ids) { schoolLayer.removeSchoolLocations(ids) }
    function syncSchoolMode() { schoolLayer.syncSchoolMode() }
    function syncSchoolOverlay() { schoolLayer.syncSchoolOverlay() }
    function syncSchoolClustering() { schoolLayer.syncSchoolClustering() }
    function syncSchoolsVisible() { schoolLayer.syncSchoolsVisible() }
    function showTravelSettings(key) { controlPanel.showTravelSettings(key) }

    readonly property var offlineStyles: [
        {label: "Offline · Claro", styleKey: "pm-light"},
        {label: "Offline · Oscuro", styleKey: "pm-dark"},
        {label: "Offline · Grises", styleKey: "pm-grayscale"}
    ]

    function selectMapStyle(styleKey) {
        var index = mapStyleState.indexOfValue(styleKey)
        if (index < 0)
            return
        mapStyleState.currentIndex = index
        savedStyle = ""
        webView.runJavaScript("window.setMapStyle(" + JSON.stringify(styleKey) + ")")
        scheduleStateSave()
    }

    function syncOfflineBasemap() {
        var baseUrl = mapReady && basemapController ? basemapController.baseUrl : ""
        if (!mapReady || baseUrl === appliedBasemapUrl)
            return
        appliedBasemapUrl = baseUrl
        var hasOffline = mapStyleState.styleModel.count > baseMapStyleCount
        if (baseUrl && !hasOffline) {
            for (let i = 0; i < offlineStyles.length; ++i)
                mapStyleState.styleModel.append(offlineStyles[i])
        } else if (!baseUrl && hasOffline) {
            let wasOffline = String(mapStyleState.currentValue).indexOf("pm-") === 0
            mapStyleState.styleModel.remove(baseMapStyleCount, offlineStyles.length)
            if (wasOffline)
                selectMapStyle("liberty")
        }
        webView.runJavaScript("window.setOfflineMapBase(" + JSON.stringify(baseUrl) + ")")
        if (offlineMode) {
            webView.runJavaScript("window.setMapStyle(" + JSON.stringify(baseUrl ? "pm-light" : "empty") + ")")
            return
        }
        if (baseUrl && savedStyle && mapStyleState.indexOfValue(savedStyle) >= 0) {
            selectMapStyle(savedStyle)
            savedStyle = ""
        }
    }

    function syncTravelEnabled() { travelLayer.syncTravelEnabled() }
    function calculateTravel() { travelLayer.calculateTravel() }
    function changeTravelAreas() { travelLayer.changeTravelAreas() }
    function scheduleTravelDistrictSuggestions() { travelLayer.scheduleTravelDistrictSuggestions() }
    function requestTravelDistrictSuggestions() { travelLayer.requestTravelDistrictSuggestions() }
    function scheduleTravel() { travelLayer.scheduleTravel() }
    function invalidateTravel() { travelLayer.invalidateTravel() }
    function scheduleSelectedSchoolTravel() { travelLayer.scheduleSelectedSchoolTravel() }
    function refreshSelectedSchoolTravel() { travelLayer.refreshSelectedSchoolTravel() }

    onMapLevelChanged: syncMapView()
    onParentCodesChanged: syncMapView()
    onSelectionCodesChanged: syncSelection()
    onSchoolModeChanged: {
        syncSchoolMode()
        syncSchoolsVisible()
    }
    onSchoolOverlayChanged: syncSchoolOverlay()
    onSelectedSchoolForTravelChanged: {
        scheduleSelectedSchoolTravel()
        mapLayerStyles.syncRoute()
    }
    onTravelEnabledChanged: {
        syncTravelEnabled()
        mapLayerStyles.syncRoute()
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
        } else {
            ensureWebView()
            scheduleTravel()
        }
    }
    onMapReadyChanged: {
        if (mapReady && mapLoadTimingId && stateStore && stateStore.taskTimings) {
            stateStore.taskTimings.finishMapLoad(mapLoadTimingId, true)
            mapLoadTimingId = 0
        }
        applySchoolsVisible()
        syncOfflineBasemap()
        syncSchoolMode()
        syncSchoolOverlay()
        syncSchoolsVisible()
        syncSchoolClustering()
        syncTravelEnabled()
        flushSchoolLocations()
        mapLayerStyles.syncAll()
        if (layerManager)
            layerManager.setMapReady(mapReady)
        scheduleTravelDistrictSuggestions()
        if (mapReady && stateReady && !cameraRestored) {
            if (savedStyle && !offlineMode) {
                if (mapStyleState.indexOfValue(savedStyle) >= 0) {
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

    onLoadingErrorChanged: {
        if (loadingError && mapLoadTimingId && stateStore && stateStore.taskTimings) {
            stateStore.taskTimings.finishMapLoad(mapLoadTimingId, false)
            mapLoadTimingId = 0
        }
    }

    Component.onDestruction: {
        if (mapLoadTimingId && stateStore && stateStore.taskTimings)
            stateStore.taskTimings.cancelMapLoad(mapLoadTimingId)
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
            mapLayerStyles.syncRoute()
        }
        function onAreaReady(requestId, method, areaJson) {
            if (method === "road") {
                root.travelBandsReady = false
                root.pendingBandsRenderId = root.travelRoadCheckBox.checked
                    && root.travelBandsCheckBox.checked ? requestId : -1
            }
            var measureId = method === "road-circle" || method === "road-radius"
                || (method === "straight" && root.travelRoadCheckBox.checked
                    && root.travelController.roadGraph.supported
                    && root.travelController.roadGraph.available
                    && root.travelMinutes.value <= root.travelController.maxRoadAreaMinutes)
                ? "null" : requestId
            root.webView.runJavaScript("window.setTravelArea(" + areaJson + "," + measureId
                + "," + JSON.stringify(method) + "," + root.travelOriginRevision + ")")
        }
        function onAreaCleared() {
            root.travelBandsReady = false
            root.pendingBandsRenderId = -1
            root.findingTravelDistricts = false
            travelDistrictSuggestionTimer.stop()
            if (root.webView) {
                const revision = root.travelOriginRevision
                root.webView.runJavaScript("window.setTravelArea(null,null,''," + revision + ")")
                root.webView.runJavaScript("window.setTravelArea(null,null,'road'," + revision + ")")
                root.webView.runJavaScript("window.setTravelArea(null,null,'road-circle'," + revision + ")")
                root.webView.runJavaScript("window.setTravelArea(null,null,'road-radius'," + revision + ")")
            }
        }
    }

    SchoolMapLayer {
        id: schoolLayer
        map: root
        mapView: root.webView
        clusterControl: root.schoolClusterCheckBox
        onLocationsBatchSent: function(count) { root.schoolLocationsBatchSent(count) }
    }

    // Ajustes de viaje: viven aquí para persistir; la UI está en las capas Origen y Áreas alcanzables.
    QtObject {
        id: schoolClusterState
        property bool checked: false
        onCheckedChanged: {
            root.syncSchoolClustering()
            root.scheduleStateSave()
        }
    }

    QtObject {
        id: travelMinutesState
        property int value: 60
        onValueChanged: {
            root.scheduleTravel()
            root.scheduleStateSave()
        }
    }
    QtObject {
        id: travelStraightState
        property bool checked: true
    }
    QtObject {
        id: travelRoadState
        property bool checked: true
    }
    QtObject {
        id: travelBandsState
        property bool checked: false
    }
    QtObject {
        id: travelTransportState
        property int currentIndex: 0
        onCurrentIndexChanged: {
            travelSpeedState.value = currentIndex === 0 ? 40 : 5
            root.scheduleTravel()
            root.scheduleSelectedSchoolTravel()
            root.scheduleStateSave()
        }
    }
    QtObject {
        id: travelSpeedState
        property int value: 40
        onValueChanged: {
            root.scheduleTravel()
            root.scheduleSelectedSchoolTravel()
            root.scheduleStateSave()
        }
    }

    TravelMapLayer {
        id: travelLayer
        map: root
        mapView: root.webView
        recalculateTimer: travelRecalculateTimer
        districtSuggestionTimer: travelDistrictSuggestionTimer
        selectedSchoolTimer: selectedSchoolTravelTimer
        straightControl: root.travelStraightCheckBox
        roadControl: root.travelRoadCheckBox
        bandsControl: root.travelBandsCheckBox
        minutesControl: root.travelMinutes
        transportControl: root.travelTransport
        speedControl: root.travelSpeed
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
                    ? root.isKnownDistrict(code) : Boolean(metadata[code])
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

        function setTravelOriginFromWeb(latitude, longitude, districtName, originRevision) {
            if (Number(originRevision) < root.travelOriginRevision)
                return
            root.travelOriginRevision = Number(originRevision)
            root.travelSuggestionHandled = false
            root.findingTravelDistricts = false
            travelDistrictSuggestionTimer.stop()
            root.travelLatitude = Number(latitude)
            root.travelLongitude = Number(longitude)
            root.travelOriginDistrict = String(districtName || "")
            root.travelOriginCriterion = ""
            root.travelHasOrigin = true
            root.travelError = ""
            if (root.travelController) {
                root.scheduleTravel()
                root.scheduleSelectedSchoolTravel()
            }
            if (root.waitingForTravelOrigin) {
                root.waitingForTravelOrigin = false
                if (!root.shortcutOriginSelection)
                    controlPanel.showTravelSettings("reach")
                root.shortcutOriginSelection = false
            }
        }

        function setTravelOriginDistrictFromWeb(districtName) {
            root.travelOriginDistrict = String(districtName || "")
        }

        function setTravelOriginCriterionFromWeb(criterion) {
            root.travelOriginCriterion = String(criterion || "")
        }

        function reportCamera(longitude, latitude, zoom) {
            if (!root.cameraRestored)
                return
            root.savedCamera = {
                longitude: Number(longitude), latitude: Number(latitude), zoom: Number(zoom)
            }
            root.scheduleStateSave()
        }

        function reportCursor(longitude, latitude, area, school) {
            root.cursorLongitude = Number(longitude)
            root.cursorLatitude = Number(latitude)
            root.cursorArea = String(area || "")
            root.cursorSchool = String(school || "")
            root.cursorValid = true
        }

        function reportZoom(zoom) {
            const value = Number(zoom)
            root.liveZoom = Number.isFinite(value) ? value : -1
        }

        function reportBearing(bearing) {
            const value = Number(bearing)
            root.mapBearing = Number.isFinite(value) ? value : 0
        }

        function clearCursor() {
            root.cursorValid = false
        }

        function reportMeasure(meters, points) {
            root.measureMeters = Number(meters) || 0
            root.measurePoints = Number(points) || 0
        }

        function reportContextMenu(longitude, latitude, x, y, area, schoolId, schoolName) {
            contextMenu.longitude = Number(longitude)
            contextMenu.latitude = Number(latitude)
            contextMenu.area = String(area || "")
            contextMenu.schoolId = String(schoolId || "")
            contextMenu.schoolName = String(schoolName || "")
            contextMenu.popup(mapSurface, Number(x) + 1, Number(y) + 1)
        }

        function reportSchoolViewport(west, south, east, north) {
            if (!root.schoolMode)
                root.offlineSchoolViewportChanged(
                    Number(west), Number(south), Number(east), Number(north))
        }

        function reportTravelError(message) {
            root.waitingForTravelOrigin = false
            root.shortcutOriginSelection = false
            root.findingTravelDistricts = false
            root.travelError = String(message)
            controlPanel.showTravelSettings("origin")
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
                if (!root.isKnownDistrict(code)) {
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
            root.districtsSuggested(
                suggestions,
                {
                    originLatitude: root.travelLatitude,
                    originLongitude: root.travelLongitude,
                    transport: travelTransportState.currentIndex === 0
                        ? "auto" : "pedestrian",
                    speed: travelSpeedState.value
                },
                root.travelController
            )
        }

        function reportTravelAreaRendered(requestId, seconds, error) {
            if (root.travelController) {
                root.travelController.reportAreaRendering(Number(requestId), Number(seconds), String(error))
                if (Number(requestId) === root.pendingBandsRenderId) {
                    root.travelBandsReady = !error
                        && root.travelController.timings.rendering !== undefined
                    root.pendingBandsRenderId = -1
                }
            }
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
        onTriggered: if (root.mapReady) root.webView.runJavaScript("window.resizeMap()")
    }

    Item {
        id: mapSurface
        objectName: root.schoolMode ? "liveMapSurface" : "selectionMapSurface"
        parent: fullscreenPopup.visible ? fullscreenPopup.contentItem : root
        anchors.fill: parent
        enabled: root.enabled
        onWidthChanged: if (root.maximized) mapResizeTimer.restart()
        onHeightChanged: if (root.maximized) mapResizeTimer.restart()

        SuggestionsChip {
            id: suggestionsChip
            visible: root.suggestionsAlert
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 36
            count: root.suggestionsCount
            onRequested: root.suggestionsRequested()
        }

        Loader {
            id: webViewLoader
            anchors.fill: parent
            anchors.margins: 1
            active: root.webViewRequested
            sourceComponent: WebEngineView {
                id: loadedWebView
                objectName: root.schoolMode
                    ? "liveSchoolsMapWebView" : "districtMapWebView"
                webChannel: districtChannel
                settings.localContentCanAccessFileUrls: true
                settings.localContentCanAccessRemoteUrls: true

                onLoadingChanged: function(loadRequest) {
                    if (loadRequest.status === WebEngineView.LoadStartedStatus) {
                        root.travelOriginRevision = 0
                        root.measuring = false
                        if (root.stateStore && root.stateStore.taskTimings) {
                            if (root.mapLoadTimingId)
                                root.stateStore.taskTimings.cancelMapLoad(root.mapLoadTimingId)
                            root.mapLoadTimingId =
                                root.stateStore.taskTimings.startMapLoad(root.schoolMode)
                        }
                        root.mapReady = false
                        root.cameraRestored = false
                    } else if (loadRequest.status === WebEngineView.LoadFailedStatus) {
                        if (root.mapLoadTimingId && root.stateStore && root.stateStore.taskTimings) {
                            root.stateStore.taskTimings.finishMapLoad(root.mapLoadTimingId, false)
                            root.mapLoadTimingId = 0
                        }
                        root.mapReady = false
                        root.loadingError = "No se pudo abrir el mapa local."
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
                    loadedWebView.profile = profile
                    if (root.basemapController)
                        root.basemapController.installOn(profile)
                    loadedWebView.url = Qt.resolvedUrl("qrc:/eduescale/gui/assets/maplibre/map.html"
                                                       + (root.offlineMode ? "?offline=1" : ""))
                }
            }
        }

        MapStatusBar {
            map: root
            anchors.left: parent.left
            anchors.bottom: parent.bottom
            anchors.leftMargin: 8
            anchors.bottomMargin: 34
            width: fullscreenContinueButton.visible
                ? Math.min(implicitWidth, Math.max(0, fullscreenContinueButton.x - x - 8))
                : implicitWidth
        }

        MapMeasurePanel {
            map: root
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: fullscreenContinueButton.visible
                ? 44 + fullscreenContinueButton.height : 72
        }

        MapContextMenu {
            id: contextMenu
            map: root
            layerStyles: mapLayerStyles
        }

        MapNavigationControls {
            id: mapNavigationControls
            map: root
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.rightMargin: 12
            anchors.bottomMargin: fullscreenContinueButton.visible
                ? 44 + fullscreenContinueButton.height : 36
        }

        TravelBandsLegend {
            id: mapLegend
            map: root
            layerStyles: mapLayerStyles
            anchors.right: parent.right
            anchors.top: fullscreenBaseDistrictButton.visible
                ? fullscreenBaseDistrictButton.bottom : maximizeButton.bottom
            anchors.rightMargin: 12
            anchors.topMargin: 8
            width: Math.min(205, parent.width - 24)
            height: Math.min(contentImplicitHeight, Math.max(0,
                fullscreenContinueButton.visible ? mapNavigationControls.y - y - 8
                    : parent.height - y - 36))
        }

        Label {
            objectName: "offlineSchoolLimitNotice"
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 36
            width: Math.min(parent.width - 24, implicitWidth + 24)
            padding: 8
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            text: root.stateStore ? root.stateStore.schoolLimitMessage : ""
            visible: root.offlineSchoolLimitExceeded && root.schoolLocationsVisible
            z: 5
            background: Rectangle {
                color: EduStyle.Style.subtleSurfaceColor
                border.color: EduStyle.Style.borderColor
                radius: EduStyle.Style.cardRadius
            }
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

        StyledButton {
            id: fullscreenBaseDistrictButton
            objectName: root.schoolMode ? "fullscreenBaseDistrictButton" : ""
            anchors.top: maximizeButton.bottom
            anchors.right: parent.right
            anchors.topMargin: 8
            anchors.rightMargin: 12
            visible: root.schoolMode && root.travelEnabled && root.maximized
            enabled: root.mapReady
            z: 5
            text: root.waitingForTravelOrigin ? "Haz clic en el mapa · Cancelar"
                : root.travelHasOrigin && root.travelOriginCriterion
                ? "Cambiar distrito base" : "Elegir distrito base"
            variant: "map"
            onClicked: {
                if (root.waitingForTravelOrigin)
                    root.cancelTravelDistrictSelection()
                else
                    root.selectTravelDistrict(true)
            }
        }

        StyledButton {
            id: fullscreenContinueButton
            objectName: "fullscreenContinueFromBaseDistrictButton"
            anchors.bottom: parent.bottom
            anchors.right: parent.right
            anchors.bottomMargin: 36
            anchors.rightMargin: 12
            visible: root.maximized && root.fullscreenContinueVisible
            enabled: root.mapReady && root.travelHasOrigin
                && root.travelOriginCriterion.length > 0 && !root.waitingForTravelOrigin
            z: 5
            text: "Siguiente"
            variant: "primary"
            onClicked: {
                fullscreenPopup.close()
                root.fullscreenContinueRequested()
            }
        }

        PlaceSearchBox {
            id: placeSearch
            map: root
            anchors.top: parent.top
            anchors.left: controlPanelToggle.right
            anchors.leftMargin: 8
            anchors.topMargin: 12
            width: Math.max(0, Math.min(320, maximizeButton.x - x - 8))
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

        DistrictMapControls {
            id: controlPanel
            map: root
            mapView: root.webView
            toggle: controlPanelToggle
            offlinePopup: offlineMapPopup
            layerStyles: mapLayerStyles
        }

        OfflineMapPopup {
            id: offlineMapPopup
            map: root
            x: mapSurface.width >= controlPanel.width + 12 + 8 + width + 12
                ? controlPanel.x + controlPanel.width + 8 : 12
            y: controlPanelToggle.y + controlPanelToggle.height + 8
            width: Math.min(380, mapSurface.width - 24)
        }

        Timer {
            interval: 30000
            running: !!root.webView && root.webView.loadProgress === 100 && !root.mapReady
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
