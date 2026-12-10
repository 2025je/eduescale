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
    property alias mapStyleSelector: mapStyleState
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
    property bool controlsExpanded: true
    property bool autoSuggestTravelDistricts: false
    property bool travelSuggestionHandled: false
    property bool findingTravelDistricts: false
    property bool travelHasOrigin: false
    property bool travelBandsReady: false
    property real travelLatitude: 0
    property real travelLongitude: 0
    property string travelOriginDistrict: ""
    property string travelOriginCriterion: ""
    property int travelOriginRevision: 0
    property bool waitingForTravelOrigin: false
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
    property string mapBoundsJson: ""
    property real mapMinimumZoom: 0
    readonly property int featureCount: districtCodes.length
    signal districtsSuggested(var suggestions, var parameters, var controller)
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
        if (!schoolMode || visible)
            ensureWebView()
    }
    function ensureWebView() { webViewRequested = true }
    function isKnownDistrict(code) {
        if (stateStore && typeof stateStore.mapDistrictProperties === "function")
            return Boolean(stateStore.mapDistrictProperties(code))
        return districtCodes.indexOf(code) >= 0
    }
    // Estado del estilo base: lo edita el selector de la capa «Mapa base».
    QtObject {
        id: mapStyleState
        property ListModel styleModel: ListModel {
            ListElement { label: "Estándar OSM"; styleKey: "osm" }
            ListElement { label: "Liberty"; styleKey: "liberty" }
            ListElement { label: "Bright"; styleKey: "bright" }
            ListElement { label: "Positron"; styleKey: "positron" }
            ListElement { label: "Dark"; styleKey: "dark" }
            ListElement { label: "Fiord"; styleKey: "fiord" }
            ListElement { label: "Topográfico"; styleKey: "topographic" }
            ListElement { label: "Satélite"; styleKey: "satellite" }
        }
        property int currentIndex: 0
        readonly property int count: styleModel.count
        readonly property string currentValue:
            currentIndex >= 0 && currentIndex < styleModel.count
                ? styleModel.get(currentIndex).styleKey : ""
        readonly property string currentText:
            currentIndex >= 0 && currentIndex < styleModel.count
                ? styleModel.get(currentIndex).label : ""
        readonly property bool enabled: root.mapReady && !root.offlineMode
        readonly property string displayText: root.offlineMode
            ? (root.basemapController && root.basemapController.available
                ? "Mapa offline" : "Sin mapa base")
            : currentText
        function indexOfValue(key) {
            for (let i = 0; i < styleModel.count; ++i) {
                if (styleModel.get(i).styleKey === key)
                    return i
            }
            return -1
        }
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
        var hasOffline = mapStyleSelector.styleModel.count > baseMapStyleCount
        if (baseUrl && !hasOffline) {
            for (let i = 0; i < offlineStyles.length; ++i)
                mapStyleSelector.styleModel.append(offlineStyles[i])
        } else if (!baseUrl && hasOffline) {
            let wasOffline = String(mapStyleSelector.currentValue).indexOf("pm-") === 0
            mapStyleSelector.styleModel.remove(baseMapStyleCount, offlineStyles.length)
            if (wasOffline)
                selectMapStyle("liberty")
        }
        webView.runJavaScript("window.setOfflineMapBase(" + JSON.stringify(baseUrl) + ")")
        if (offlineMode) {
            webView.runJavaScript("window.setMapStyle(" + JSON.stringify(baseUrl ? "pm-light" : "empty") + ")")
            return
        }
        if (baseUrl && savedStyle && mapStyleSelector.indexOfValue(savedStyle) >= 0) {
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
            if (schoolMode)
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
            if (method === "road")
                root.travelBandsReady = root.travelRoadCheckBox.checked
                    && root.travelBandsCheckBox.checked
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
            root.travelHasOrigin = true
            root.travelError = ""
            if (root.travelController) {
                root.scheduleTravel()
                root.scheduleSelectedSchoolTravel()
            }
            if (root.waitingForTravelOrigin) {
                root.waitingForTravelOrigin = false
                controlPanel.showTravelSettings("reach")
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

        function reportSchoolViewport(west, south, east, north) {
            if (!root.schoolMode)
                root.offlineSchoolViewportChanged(
                    Number(west), Number(south), Number(east), Number(north))
        }

        function reportTravelError(message) {
            root.waitingForTravelOrigin = false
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

        // El listado de distritos del alcance queda minimizado como aviso sobre el mapa.
        Rectangle {
            id: suggestionsChip
            objectName: "travelDistrictSuggestionsChip"
            visible: root.suggestionsAlert
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 36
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
                running: suggestionsChip.visible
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
                    text: root.suggestionsCount > 0
                        ? root.suggestionsCount + " distritos en el alcance"
                        : "Distritos del alcance"
                    color: "#FFFFFF"
                    font.bold: true
                    anchors.verticalCenter: parent.verticalCenter
                }
            }

            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: root.suggestionsRequested()
            }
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

        ScrollView {
            id: mapLegend
            objectName: "travelBandsLegend"
            anchors.right: parent.right
            anchors.top: maximizeButton.bottom
            anchors.rightMargin: 12
            anchors.topMargin: 8
            width: Math.min(205, parent.width - 24)
            height: Math.min(mapLegendContent.implicitHeight, Math.max(0, parent.height - y - 36))
            contentWidth: availableWidth
            clip: true
            visible: root.travelEnabled
                && root.travelRoadCheckBox.checked && root.travelBandsCheckBox.checked
            z: 5
            Loader {
                id: mapLegendContent
                width: mapLegend.availableWidth
                active: mapLegend.visible
                sourceComponent: bandLegendComponent
            }
        }

        Component {
            id: bandLegendComponent
            Rectangle {
                implicitWidth: 205
                implicitHeight: legendContents.implicitHeight + 20
                radius: EduStyle.Style.cardRadius
                color: EduStyle.Style.surfaceColor
                border.color: EduStyle.Style.borderColor

                ColumnLayout {
                    id: legendContents
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 4
                    Label {
                        text: "Tiempo por carretera"
                        font.bold: true
                        Layout.fillWidth: true
                    }
                    Repeater {
                        model: [
                            mapLayerStyles.styles.reach.band1 || "#1A9850",
                            mapLayerStyles.styles.reach.band2 || "#B6DB6C",
                            mapLayerStyles.styles.reach.band3 || "#FDAE61",
                            mapLayerStyles.styles.reach.band4 || "#D7191C"
                        ]
                        delegate: RowLayout {
                                            id: legendItem
                            required property int index
                            required property string modelData
                            spacing: 6
                                            Rectangle { width: 18; height: 12; color: legendItem.modelData }
                            Label {
                                objectName: "travelBandLegendItem"
                                                text: "Hasta " + (root.travelMinutes.value * (legendItem.index + 1) / 4) + " min"
                                Layout.fillWidth: true
                            }
                        }
                    }
                    Label {
                        text: "○  Radio de " + (mapLayerStyles.styles.reach.radiusKm || 5) + " km"
                        Layout.fillWidth: true
                    }
                    Label {
                        text: "Alcance aproximado"
                        color: EduStyle.Style.mutedTextColor
                        font.pixelSize: 11
                        Layout.fillWidth: true
                    }
                    Label {
                        objectName: "travelBandsStatus"
                        visible: !root.travelBandsReady
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        color: EduStyle.Style.mutedTextColor
                        text: {
                            if (!root.travelHasOrigin)
                                return "Elige un punto de partida."
                            if (!root.travelController)
                                return "El cálculo vial no está disponible."
                            if (!root.travelController.roadGraph.supported)
                                return "Las rutas requieren Python 3.12 o superior."
                            if (!root.travelController.roadGraph.available)
                                return "Descarga la red vial para calcular las zonas."
                            if (root.travelMinutes.value > root.travelController.maxRoadAreaMinutes)
                                return "El máximo por carretera es 120 minutos."
                            if (root.travelController.busy)
                                return "Calculando zonas..."
                            if (root.travelController.status.startsWith("No se pudo"))
                                return root.travelController.status
                            return "Esperando cálculo de las zonas..."
                        }
                    }
                }
            }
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
                root.webView.runJavaScript(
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
                root.webView.runJavaScript(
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
                    root.webView.runJavaScript("window.clearPlaceHighlight()")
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

        DistrictMapControls {
            id: controlPanel
            map: root
            mapView: root.webView
            toggle: controlPanelToggle
            offlinePopup: offlineMapPopup
            layerStyles: mapLayerStyles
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
