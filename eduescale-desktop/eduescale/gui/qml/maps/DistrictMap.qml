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
    property var travelController: null
    property bool travelEnabled: false
    property bool travelHasOrigin: false
    property real travelLatitude: 0
    property real travelLongitude: 0
    property string travelOriginDistrict: ""
    property bool waitingForTravelOrigin: false
    property string travelError: ""
    property var selectedSchoolForTravel: null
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
    readonly property int expectedFeatureCount: {
        if (mapLevel === "department")
            return Object.keys(departmentMetadata).length

        var count = 0
        if (mapLevel === "province") {
            var provinceCodes = Object.keys(provinceMetadata)
            for (var index = 0; index < provinceCodes.length; index++) {
                var province = provinceMetadata[provinceCodes[index]]
                if (parentCodes.indexOf(province.departmentCode) >= 0)
                    count++
            }
            return count
        }
        for (var parentIndex = 0; parentIndex < parentCodes.length; parentIndex++) {
            var selectedProvince = provinceMetadata[parentCodes[parentIndex]]
            if (selectedProvince)
                count += selectedProvince.districtCount
        }
        return count
    }
    signal mapSelectionChanged(string level, var codes)
    signal schoolSelected(string schoolId)
    signal schoolLocationsBatchSent(int count)

    function syncMapView() {
        if (!mapReady)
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
            var batch = pendingSchoolBatches[0]
            var count = Math.min(
                maxSchoolLocationsPerUpdate - locations.length,
                batch.locations.length - batch.offset
            )
            for (var index = 0; index < count; index++)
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
        travelController.calculate(
            travelLatitude, travelLongitude, travelMinutes.value,
            travelMethod.currentIndex === 0 ? "straight" : "road",
            travelTransport.currentIndex === 0 ? "auto" : "pedestrian",
            travelSpeed.value
        )
    }

    function invalidateTravel() {
        travelRecalculateTimer.stop()
        if (travelController)
            travelController.invalidate()
    }

    function calculateSelectedSchoolTravel(details) {
        selectedSchoolForTravel = details
        scheduleSelectedSchoolTravel()
    }

    function scheduleSelectedSchoolTravel() {
        if (!travelController || !travelEnabled || !travelHasOrigin
                || !selectedSchoolForTravel) {
            if (travelController)
                travelController.clearSchoolMetrics()
            return
        }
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
            travelMethod.currentIndex === 0 ? "straight" : "road",
            travelTransport.currentIndex === 0 ? "auto" : "pedestrian",
            travelSpeed.value
        )
    }

    onMapLevelChanged: syncMapView()
    onParentCodesChanged: syncMapView()
    onSelectionCodesChanged: syncSelection()
    onSchoolModeChanged: syncSchoolMode()
    onSchoolOverlayChanged: syncSchoolOverlay()
    onTravelEnabledChanged: syncTravelEnabled()
    onTravelControllerChanged: travelRecalculateTimer.stop()
    onVisibleChanged: {
        if (!visible) {
            if (fullscreenPopup.visible)
                fullscreenPopup.close()
            invalidateTravel()
            if (travelController)
                travelController.clearSchoolMetrics()
        }
    }
    onMapReadyChanged: {
        syncMapView()
        syncSchoolMode()
        syncSchoolOverlay()
        syncSchoolClustering()
        syncTravelEnabled()
        flushSchoolLocations()
    }

    Connections {
        target: root.travelController
        function onAreaReady(requestId, areaJson) {
            webView.runJavaScript("window.setTravelArea(" + areaJson + "," + requestId + ")")
        }
        function onAreaCleared() {
            webView.runJavaScript("window.setTravelArea(null)")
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
        id: selectedSchoolTravelTimer
        interval: 100
        repeat: false
        onTriggered: root.refreshSelectedSchoolTravel()
    }

    QtObject {
        id: mapBridge
        objectName: root.schoolMode ? "liveMapBridge" : "mapBridge"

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
            for (var index = 0; index < codes.length; index++) {
                var code = String(codes[index])
                var knownCode = root.mapLevel === "district"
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
            var recalculate = root.travelController
                && (travelRecalculateTimer.running || root.travelController.hasArea
                    || root.travelController.busy)
            root.travelLatitude = Number(latitude)
            root.travelLongitude = Number(longitude)
            root.travelOriginDistrict = String(districtName || "")
            root.travelHasOrigin = true
            root.travelError = ""
            if (root.travelController) {
                root.invalidateTravel()
                root.travelController.clearSchoolMetrics()
                root.scheduleSelectedSchoolTravel()
                if (recalculate && root.travelEnabled)
                    travelRecalculateTimer.restart()
            }
            if (root.waitingForTravelOrigin) {
                root.waitingForTravelOrigin = false
                travelPopup.open()
            }
        }

        function setTravelOriginDistrictFromWeb(districtName) {
            root.travelOriginDistrict = String(districtName || "")
        }

        function reportTravelError(message) {
            root.waitingForTravelOrigin = false
            root.travelError = String(message)
            travelPopup.open()
        }

        function reportTravelAreaRendered(requestId, seconds, error) {
            if (root.travelController)
                root.travelController.reportAreaRendering(Number(requestId), Number(seconds), String(error))
        }

        function reportMapReady(level, count, requestId, zoom, boundsJson, minZoom) {
            if (Number(requestId) !== root.mapRequestId
                    || String(level) !== root.mapLevel)
                return
            if (Number(count) !== root.expectedFeatureCount) {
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
        onTriggered: if (root.mapReady) webView.runJavaScript("if (map) map.resize()")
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
                if (loadRequest.status === WebEngineView.LoadFailedStatus) {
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
            webView.url = Qt.resolvedUrl("qrc:/eduescale/gui/assets/maplibre/map.html")
        }

        StyledButton {
            id: maximizeButton
            objectName: root.schoolMode ? "liveMapMaximizeButton" : "selectionMapMaximizeButton"
            anchors.bottom: parent.bottom
            anchors.left: parent.left
            anchors.margins: 12
            z: 4
            enabled: root.mapReady
            text: root.maximized ? "Restaurar mapa" : "Maximizar mapa"
            Accessible.name: text
            onClicked: {
                if (root.maximized)
                    fullscreenPopup.close()
                else
                    fullscreenPopup.open()
            }
        }

        Rectangle {
            anchors.bottom: maximizeButton.top
            anchors.left: parent.left
            anchors.leftMargin: 12
            anchors.bottomMargin: 8
            width: schoolClusterCheckBox.implicitWidth + 16
            height: schoolClusterCheckBox.implicitHeight + 8
            radius: EduStyle.Style.controlRadius
            color: EduStyle.Style.surfaceColor
            border.color: EduStyle.Style.borderColor
            visible: root.schoolMode || root.schoolOverlay
            z: 4

            StyledCheckBox {
                id: schoolClusterCheckBox
                objectName: root.schoolMode ? "liveSchoolClusterCheckBox" : "selectionSchoolClusterCheckBox"
                anchors.centerIn: parent
                checked: false
                enabled: root.mapReady
                text: "Agrupar colegios"
                Accessible.name: text
                onCheckedChanged: root.syncSchoolClustering()
            }
        }

        StyledComboBox {
            id: mapStyleSelector
            objectName: root.schoolMode
                ? "liveMapStyleSelector" : "mapStyleSelector"
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.margins: 12
            width: EduStyle.Style.mapStyleSelectorWidth
            implicitHeight: EduStyle.Style.mapStyleSelectorHeight
            z: 2
            enabled: root.mapReady
            textRole: "label"
            valueRole: "styleKey"
            model: ListModel {
                ListElement { label: "Estándar OSM"; styleKey: "osm" }
                ListElement { label: "Liberty"; styleKey: "liberty" }
                ListElement { label: "Bright"; styleKey: "bright" }
                ListElement { label: "Positron"; styleKey: "positron" }
                ListElement { label: "Dark"; styleKey: "dark" }
                ListElement { label: "Fiord"; styleKey: "fiord" }
                ListElement { label: "Topográfico"; styleKey: "topographic" }
                ListElement { label: "Satélite"; styleKey: "satellite" }
            }

            StyledButton {
                id: travelButton
                objectName: root.schoolMode ? "liveTravelButton" : "selectionTravelButton"
                anchors.top: mapStyleSelector.bottom
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.topMargin: 8
                z: 2
                visible: root.travelEnabled
                enabled: root.mapReady
                text: "Tiempo de viaje"
                onClicked: travelPopup.open()
            }

            Label {
                anchors.top: travelButton.bottom
                anchors.left: parent.left
                anchors.margins: 12
                z: 2
                visible: root.waitingForTravelOrigin
                text: "Haz clic en el mapa para elegir el origen."
                color: EduStyle.Style.textColor
            }

            Popup {
                id: travelPopup
                objectName: "travelTimePopup"
                x: 12
                y: Math.min(travelButton.y + travelButton.height + 4, mapSurface.height - 100)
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
                            onValueChanged: root.invalidateTravel()
                        }
                        Label { text: "Método" }
                        StyledComboBox {
                            id: travelMethod
                            objectName: "travelMethod"
                            Layout.fillWidth: true
                            model: ["Línea recta (estimación)", "Por carretera (offline)"]
                            onCurrentIndexChanged: {
                                root.invalidateTravel()
                                root.scheduleSelectedSchoolTravel()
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
                                root.invalidateTravel()
                                root.scheduleSelectedSchoolTravel()
                            }
                        }
                        Label {
                            visible: travelMethod.currentIndex === 0
                            text: "Velocidad estimada (km/h)"
                        }
                        SpinBox {
                            id: travelSpeed
                            objectName: "travelSpeed"
                            visible: travelMethod.currentIndex === 0
                            from: 1
                            to: 200
                            value: 40
                            editable: true
                            onValueChanged: {
                                root.invalidateTravel()
                                root.scheduleSelectedSchoolTravel()
                            }
                        }
                        Label {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            text: travelMethod.currentIndex === 0
                                ? "La línea recta no sigue calles ni obstáculos."
                                : "Área aproximada, hasta 120 minutos. Sin tráfico en tiempo real; los accesos hasta la red vial no se incluyen."
                        }
                        Label {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            visible: travelMethod.currentIndex === 1 && root.travelController
                                && !root.travelController.roadGraph.supported
                            text: "Las rutas por carretera requieren Python 3.12 o superior."
                        }
                        StyledButton {
                            objectName: "downloadRoadGraphButton"
                            Layout.fillWidth: true
                            visible: travelMethod.currentIndex === 1 && root.travelController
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
                        StyledButton {
                            objectName: "calculateTravelButton"
                            Layout.fillWidth: true
                            text: "Calcular área de alcance"
                            variant: "primary"
                            enabled: root.travelController && root.travelHasOrigin
                                && !root.travelController.busy
                                && (travelMethod.currentIndex === 0
                                    || (root.travelController.roadGraph.supported
                                        && root.travelController.roadGraph.available))
                            onClicked: root.calculateTravel()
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
                            Layout.fillWidth: true
                            visible: root.travelController && (root.travelController.hasArea
                                || travelRecalculateTimer.running)
                            text: "Quitar área de alcance"
                            onClicked: root.invalidateTravel()
                        }
                    }
                }
            }
            onActivated: function(index) {
                webView.runJavaScript(
                    "window.setMapStyle("
                        + JSON.stringify(model.get(index).styleKey) + ")"
                )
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
            text: "Cargando mapa..."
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
