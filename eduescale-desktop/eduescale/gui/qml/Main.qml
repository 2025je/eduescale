pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Universal
import QtQuick.Dialogs
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Dialogs 1.0
import EduEscale.Gui.Pages 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

ApplicationWindow {
    id: window
    required property var viewModel
    property var trayController: null
    minimumWidth: 560
    minimumHeight: 600
    visible: true
    title: "EduEscale | Buscador de colegios"
    color: canvasColor
    font.pixelSize: EduStyle.Style.bodyFontSize

    readonly property bool darkTheme: viewModel.darkTheme
    property real textScale: 1
    readonly property color canvasColor: EduStyle.Style.canvasColor
    readonly property color surfaceColor: EduStyle.Style.surfaceColor
    readonly property color subtleSurfaceColor: EduStyle.Style.subtleSurfaceColor
    readonly property color disabledSurfaceColor: EduStyle.Style.disabledSurfaceColor
    readonly property color disabledBorderColor: EduStyle.Style.disabledBorderColor
    readonly property color disabledTextColor: EduStyle.Style.disabledTextColor
    readonly property color primaryColor: EduStyle.Style.primaryColor
    readonly property color primaryHoverColor: EduStyle.Style.primaryHoverColor
    readonly property color primaryActiveColor: EduStyle.Style.primaryActiveColor
    readonly property color primarySubtleColor: EduStyle.Style.primarySubtleColor
    readonly property color primarySubtleHoverColor:
        EduStyle.Style.primarySubtleHoverColor
    readonly property color primaryBorderColor: EduStyle.Style.primaryBorderColor
    readonly property color primaryEmphasisColor: EduStyle.Style.primaryEmphasisColor
    readonly property color borderColor: EduStyle.Style.borderColor
    readonly property color textColor: EduStyle.Style.textColor
    readonly property color mutedTextColor: EduStyle.Style.mutedTextColor
    readonly property int appTitleFontSize: EduStyle.Style.appTitleFontSize
    readonly property int sectionTitleFontSize: EduStyle.Style.sectionTitleFontSize
    readonly property int bodyFontSize: EduStyle.Style.bodyFontSize
    readonly property int smallFontSize: EduStyle.Style.smallFontSize
    readonly property int captionFontSize: EduStyle.Style.captionFontSize
    readonly property int cardRadius: EduStyle.Style.cardRadius
    readonly property int controlRadius: EduStyle.Style.controlRadius
    readonly property int compactButtonHeight: EduStyle.Style.compactButtonHeight
    readonly property int actionButtonHeight: EduStyle.Style.actionButtonHeight
    property alias filterNotice: searchConfiguration.filterNotice
    property string pendingAction: ""
    property string pendingOutputUrl: ""
    property var pendingSearches: []
    property string pendingEduEscalePassword: ""
    property bool pendingEduEscaleProtected: false
    property bool pendingEduEscaleCompressed: false
    property alias mapLevel: searchConfiguration.mapLevel
    property alias selectedDepartmentCodes: searchConfiguration.selectedDepartmentCodes
    property alias selectedProvinceCodes: searchConfiguration.selectedProvinceCodes
    property alias selectedDistrictCodes: searchConfiguration.selectedDistrictCodes
    property int workflowStep: WorkflowStepper.BaseDistrict
    property string schoolWizardState: "starting"
    property var selectedSchoolDetails: ({})
    property alias selectedOfflineSchoolDetails: searchConfiguration.selectedOfflineSchoolDetails
    property string schoolWizardErrorTitle: ""
    property string schoolWizardErrorDetails: ""
    readonly property real dashboardHeaderBottom:
        dashboardHeader.y + dashboardHeader.height
    readonly property real workflowNavigationBottom:
        wizardStepHeader.y + wizardStepHeader.height

    Universal.theme: viewModel.highContrast || viewModel.themeMode === "system"
        ? Universal.System
        : darkTheme ? Universal.Dark : Universal.Light
    Universal.accent: primaryColor
    Universal.background: surfaceColor
    Universal.foreground: textColor

    Binding {
        target: EduStyle.Style
        property: "darkTheme"
        value: window.viewModel.darkTheme
    }
    Binding {
        target: EduStyle.Style
        property: "highContrast"
        value: window.viewModel.highContrast
    }
    Binding {
        target: EduStyle.Style
        property: "textScale"
        value: window.textScale
    }

    readonly property var travelDistrictSuggestionModel:
        viewModel.travelDistrictSuggestionModel

    property string travelDistrictSortKey: ""
    property bool travelSuggestionsAlert: false
    property bool travelDistrictSortAscending: true
    property bool windowStateReady: false
    property bool exportStateReady: false
    property bool includeGoogleMapsDefault: false

    function saveExportState() {
        if (exportStateReady)
            viewModel.saveUiState("export", JSON.stringify({
                compressed: eduEscaleOptionsDialog.compressed,
                protectedFile: eduEscaleOptionsDialog.protectedFile,
                includeGoogleMaps: includeGoogleMapsDefault
            }))
    }
    function saveUiStateOnExit() {
        saveWindowState()
        searchConfiguration.saveState()
        schoolWizardPage.saveMapState()
        saveExportState()
    }

    Component.onCompleted: {
        width = viewModel.windowWidth
        height = viewModel.windowHeight
        var accessibilityState = JSON.parse(viewModel.loadUiState("accessibility"))
        if ([1, 1.25, 1.5].indexOf(accessibilityState.textScale) >= 0)
            textScale = accessibilityState.textScale
        var exportState = JSON.parse(viewModel.loadUiState("export"))
        if (typeof exportState.compressed === "boolean")
            eduEscaleOptionsDialog.compressed = exportState.compressed
        if (typeof exportState.protectedFile === "boolean")
            eduEscaleOptionsDialog.protectedFile = exportState.protectedFile
        if (typeof exportState.includeGoogleMaps === "boolean")
            includeGoogleMapsDefault = exportState.includeGoogleMaps
        exportStateReady = true
    }
    Connections {
        target: eduEscaleOptionsDialog
        function onCompressedChanged() { window.saveExportState() }
        function onProtectedFileChanged() { window.saveExportState() }
    }
    Connections {
        target: exportConfirmationDialog
        function onIncludeGoogleMapsChanged() {
            if (exportConfirmationDialog.visible && exportConfirmationDialog.showGoogleMapsOption) {
                window.includeGoogleMapsDefault = exportConfirmationDialog.includeGoogleMaps
                window.saveExportState()
            }
        }
    }

    function saveWindowState() {
        if (!windowStateReady || visibility === Window.Minimized || !visible)
            return
        var maximized = visibility === Window.Maximized || visibility === Window.FullScreen
        if (!maximized) {
            windowNormalX = x
            windowNormalY = y
            viewModel.saveWindowSize(width, height)
        }
        viewModel.saveUiState("window", JSON.stringify({
            x: maximized ? windowNormalX : x,
            y: maximized ? windowNormalY : y,
            maximized: maximized
        }))
    }

    property int windowNormalX: x
    property int windowNormalY: y
    function scheduleWindowState() {
        if (windowStateReady && visible && visibility !== Window.Minimized)
            windowStateTimer.restart()
    }
    onXChanged: scheduleWindowState()
    onYChanged: scheduleWindowState()
    onWidthChanged: scheduleWindowState()
    onHeightChanged: scheduleWindowState()
    onVisibilityChanged: scheduleWindowState()
    Timer {
        id: windowStateTimer
        interval: 500
        onTriggered: window.saveWindowState()
    }

    onClosing: function(closeEvent) {
        saveWindowState()
        if (trayController && trayController.hideToTray()) {
            closeEvent.accepted = false
        } else if (trayController) {
            trayController.shutdown()
        } else {
            viewModel.shutdown()
        }
    }

    function effectiveDistrictCodes() { return searchConfiguration.effectiveDistrictCodes() }
    function updateMapSelection(level, codes) { searchConfiguration.updateMapSelection(level, codes) }
    function clearMapSelection() { searchConfiguration.clearMapSelection() }
    function clearLocationSelection() { searchConfiguration.clearLocationSelection() }
    function selectedManagement() { return searchConfiguration.selectedManagement() }
    function selectedLevels() { return searchConfiguration.selectedLevels() }
    function addFilterSet() { searchConfiguration.addFilterSet() }
    function selectedFilterSets() { return searchConfiguration.selectedFilterSets() }
    function currentSearchSummary() { return searchConfiguration.currentSearchSummary() }

    function formatDistrictDistance(metric) {
        if (!metric)
            return travelDistrictSuggestionsDialog.metricsController
                && travelDistrictSuggestionsDialog.metricsController.districtMetricsBusy
                ? "Calculando…" : "—";
        if (metric.state === "loading")
            return "Calculando…";
        if (metric.state === "error")
            return "—";
        return Number(metric.distanceKm).toFixed(1);
    }

    function formatDistrictDuration(metric) {
        if (!metric)
            return travelDistrictSuggestionsDialog.metricsController
                && travelDistrictSuggestionsDialog.metricsController.districtMetricsBusy
                ? "Calculando…" : "—";
        if (metric.state === "loading")
            return "Calculando…";
        if (metric.state === "error")
            return "—";
        var minutes = Math.round(Number(metric.seconds) / 60);
        if (minutes < 60)
            return minutes + " min";
        var hours = Math.floor(minutes / 60);
        var remainingMinutes = minutes % 60;
        return remainingMinutes
            ? hours + " h " + remainingMinutes + " min"
            : hours + " h";
    }

    function districtMetricSortValue(metric, propertyName) {
        if (!metric || metric.state !== "ready")
            return Number.MAX_VALUE;
        var value = Number(metric[propertyName]);
        return Number.isFinite(value) && value >= 0 ? value : Number.MAX_VALUE;
    }

    function applyTravelDistrictSort() {
        if (!travelDistrictSortKey.length)
            return;
        travelDistrictSuggestionModel.sortRows(
            travelDistrictSortKey, travelDistrictSortAscending
        );
    }

    function sortTravelDistrictSuggestions(sortKey) {
        if (travelDistrictSortKey === sortKey)
            travelDistrictSortAscending = !travelDistrictSortAscending;
        else {
            travelDistrictSortKey = sortKey;
            travelDistrictSortAscending = true;
        }
        applyTravelDistrictSort();
    }

    function travelDistrictSortHeaderText(label, sortKey) {
        if (travelDistrictSortKey !== sortKey)
            return label;
        return label + (travelDistrictSortAscending ? " ↑" : " ↓");
    }

    function syncTravelDistrictMetrics() {
        var controller = travelDistrictSuggestionsDialog.metricsController;
        if (!controller)
            return;
        var metrics = controller.districtMetrics;
        for (let index = 0; index < travelDistrictSuggestionModel.count; index++) {
            let code = travelDistrictSuggestionModel.get(index).code;
            let districtMetrics = metrics[code] || {};
            travelDistrictSuggestionModel.setRoleData(
                index, "straightDistanceSortValue",
                districtMetricSortValue(districtMetrics.straight, "distanceKm")
            );
            travelDistrictSuggestionModel.setRoleData(
                index, "straightDurationSortValue",
                districtMetricSortValue(districtMetrics.straight, "seconds")
            );
            travelDistrictSuggestionModel.setRoleData(
                index, "roadDistanceSortValue",
                districtMetricSortValue(districtMetrics.road, "distanceKm")
            );
            travelDistrictSuggestionModel.setRoleData(
                index, "roadDurationSortValue",
                districtMetricSortValue(districtMetrics.road, "seconds")
            );
            travelDistrictSuggestionModel.setRoleData(
                index, "straightDistanceText",
                formatDistrictDistance(districtMetrics.straight)
            );
            travelDistrictSuggestionModel.setRoleData(
                index, "straightDurationText",
                formatDistrictDuration(districtMetrics.straight)
            );
            travelDistrictSuggestionModel.setRoleData(
                index, "roadDistanceText",
                formatDistrictDistance(districtMetrics.road)
            );
            travelDistrictSuggestionModel.setRoleData(
                index, "roadDurationText",
                formatDistrictDuration(districtMetrics.road)
            );
        }
        applyTravelDistrictSort();
        travelDistrictSuggestionsDialog.metricsError = controller.districtMetricsError;
    }

    function showTravelDistrictSuggestions(suggestions, parameters, controller) {
        travelDistrictSuggestionModel.clear();
        travelDistrictSortKey = "";
        travelDistrictSortAscending = true;
        travelDistrictSuggestionsDialog.errorMessage = "";
        travelDistrictSuggestionsDialog.metricsError = "";
        if (travelDistrictSuggestionsDialog.metricsController)
            travelDistrictSuggestionsDialog.metricsController.cancelDistrictMetrics();
        travelDistrictSuggestionsDialog.metricsController = null;
        if (!suggestions || typeof suggestions.length !== "number") {
            travelDistrictSuggestionsDialog.errorMessage =
                "No se pudo interpretar la lista de distritos sugeridos.";
            alertTravelSuggestions();
            return;
        }

        var seen = new Set();
        var destinations = [];
        for (let index = 0; index < suggestions.length; index++) {
            let suggestion = suggestions[index];
            let code = suggestion ? String(suggestion.code) : "";
            if (seen.has(code))
                continue;
            let latitude = suggestion ? Number(suggestion.latitude) : NaN;
            let longitude = suggestion ? Number(suggestion.longitude) : NaN;
            if (!Number.isFinite(latitude) || !Number.isFinite(longitude)
                    || latitude < -90 || latitude > 90
                    || longitude < -180 || longitude > 180) {
                travelDistrictSuggestionModel.clear();
                travelDistrictSuggestionsDialog.errorMessage =
                    "Un distrito no tiene un punto representativo válido.";
                alertTravelSuggestions();
                return;
            }
            let properties = viewModel.mapDistrictProperties(code);
            if (!properties) {
                travelDistrictSuggestionModel.clear();
                travelDistrictSuggestionsDialog.errorMessage =
                    "No se pudo cargar la información de los distritos sugeridos.";
                alertTravelSuggestions();
                return;
            }
            seen.add(code);
            destinations.push({code, latitude, longitude});
            let label = [properties.district, properties.province, properties.department]
                .filter(Boolean).join(" · ");
            travelDistrictSuggestionModel.append({
                code: code,
                label: label,
                selected: true,
                straightDistanceSortValue: Number.MAX_VALUE,
                straightDurationSortValue: Number.MAX_VALUE,
                roadDistanceSortValue: Number.MAX_VALUE,
                roadDurationSortValue: Number.MAX_VALUE,
                straightDistanceText: "Calculando…",
                straightDurationText: "Calculando…",
                roadDistanceText: "Calculando…",
                roadDurationText: "Calculando…"
            });
        }
        if (travelDistrictSuggestionModel.count === 0)
            travelDistrictSuggestionsDialog.errorMessage =
                "No se encontraron distritos que intersecten el área de alcance.";
        else if (!controller || !parameters) {
            travelDistrictSuggestionsDialog.metricsError =
                "No se pudieron iniciar los cálculos de distancia y tiempo.";
        } else {
            travelDistrictSuggestionsDialog.metricsController = controller;
            controller.calculateDistrictDistanceTimes(
                JSON.stringify(destinations),
                Number(parameters.originLatitude),
                Number(parameters.originLongitude),
                String(parameters.transport),
                Number(parameters.speed)
            );
        }
        alertTravelSuggestions();
        syncTravelDistrictMetrics();
    }

    function alertTravelSuggestions() {
        if (workflowStep === WorkflowStepper.Suggestions)
            openTravelDistrictSuggestions();
        else if (!travelDistrictSuggestionsDialog.visible)
            travelSuggestionsAlert = true;
    }

    function openTravelDistrictSuggestions() {
        travelSuggestionsAlert = false;
        travelDistrictSuggestionsDialog.minimized = false;
        travelDistrictSuggestionsDialog.open();
    }

    function minimizeTravelDistrictSuggestions() {
        travelDistrictSuggestionsDialog.minimized = true;
        travelDistrictSuggestionsDialog.close();
        travelSuggestionsAlert = true;
    }

    function startDistrictSuggestions() {
        if (!schoolWizardPage.exportOrigin()) {
            workflowStep = WorkflowStepper.BaseDistrict
            return
        }
        travelDistrictSuggestionModel.clear()
        travelSuggestionsAlert = false
        travelDistrictSuggestionsDialog.errorMessage = ""
        workflowStep = WorkflowStepper.Suggestions
    }

    function fileNameFromUrl(url) {
        var path = url.split(/[?#]/)[0]
        var fileName = path.substring(path.lastIndexOf("/") + 1)
        return decodeURIComponent(fileName)
    }

    function openPendingConfirmation() {
        var operation = pendingAction
        var origin = schoolWizardPage.exportOrigin()
        if (!origin) {
            pendingEduEscalePassword = ""
            pendingEduEscaleProtected = false
            pendingEduEscaleCompressed = false
            errorDialog.title = "Selecciona un distrito base"
            errorDialog.details = "Elige un distrito de origen antes de exportar."
            errorDialog.open()
            return
        }
        exportConfirmationDialog.title = operation === "excel"
            ? "Confirmar exportación Excel"
            : operation === "pdf"
            ? "Confirmar exportación PDF"
            : "Confirmar exportación .eduescale"
        exportConfirmationDialog.description =
            operation === "eduescale" && pendingEduEscaleProtected
            ? "Se guardará un archivo .eduescale protegido con contraseña."
            : operation === "eduescale" && pendingEduEscaleCompressed
            ? "Se guardará un archivo .eduescale comprimido."
            : "Se generará un archivo con los datos exportados."
        exportConfirmationDialog.continueLabel = "Generar archivo"
        exportConfirmationDialog.destinationName = fileNameFromUrl(pendingOutputUrl)
        exportConfirmationDialog.searchSummary = currentSearchSummary()
        exportConfirmationDialog.showGoogleMapsOption = operation === "excel" || operation === "pdf"
        exportConfirmationDialog.includeGoogleMaps = exportConfirmationDialog.showGoogleMapsOption
            && includeGoogleMapsDefault
        exportConfirmationDialog.originLabel = origin.nombre
        exportConfirmationDialog.showDistanceOption = operation === "excel" || operation === "pdf"
        exportConfirmationDialog.roadAvailable = viewModel.travelTimes.results.roadGraph.supported
            && viewModel.travelTimes.results.roadGraph.available
        exportConfirmationDialog.open()
    }

    function startSchoolSearch() {
        if (!schoolWizardPage.exportOrigin()) {
            workflowStep = WorkflowStepper.BaseDistrict
            return
        }
        schoolWizardState = "starting"
        selectedSchoolDetails = ({})
        schoolWizardErrorTitle = ""
        schoolWizardErrorDetails = ""
        schoolWizardPage.clearSchoolLocations()
        workflowStep = WorkflowStepper.Searching
        viewModel.startSearch(pendingOutputUrl, pendingSearches)
        if (!viewModel.operationRunning && workflowStep === WorkflowStepper.Searching)
            workflowStep = WorkflowStepper.Review
    }

    function returnToSearchConfiguration() {
        workflowStep = WorkflowStepper.Filters
        selectedSchoolDetails = ({})
        schoolWizardState = "starting"
        schoolWizardErrorTitle = ""
        schoolWizardErrorDetails = ""
    }

    function requestConfirmation(operation, outputUrl) {
        pendingAction = operation
        pendingOutputUrl = outputUrl
        pendingSearches = selectedFilterSets()
        if (operation === "search") {
            workflowStep = WorkflowStepper.Review
            return
        }
        openPendingConfirmation()
    }

    ColumnLayout {
        id: dashboardShell
        objectName: "dashboardShell"
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        spacing: 0

        DashboardHeader {
            id: dashboardHeader
            Layout.fillWidth: true
            Layout.leftMargin: 12
            Layout.rightMargin: 12
            Layout.topMargin: 4
            Layout.bottomMargin: 0
            viewModel: window.viewModel
            onLogsRequested: logViewerDialog.open()
            onTimingsRequested: taskTimingsDialog.open()
            onAnalyticsRequested: analyticsDialog.open()
            onHistoryRequested: exportHistoryDialog.open()
            onAboutRequested: aboutDialog.open()
            textScale: window.textScale
            onTextScaleRequested: scale => {
                window.textScale = scale
                window.viewModel.saveUiState("accessibility", JSON.stringify({textScale: scale}))
            }
        }

        WorkflowStepper {
            id: wizardStepHeader
            Layout.fillWidth: true
            Layout.leftMargin: 12
            Layout.rightMargin: 12
            Layout.topMargin: 4
            Layout.bottomMargin: 4
            workflowStep: window.workflowStep
        }

        RowLayout {
            objectName: "offlineDatabaseReminder"
            visible: window.viewModel.offlineDatabaseReminderDue
            Layout.fillWidth: true
            Layout.leftMargin: 12
            Layout.rightMargin: 12

            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: "La base offline tiene al menos una semana. Puedes actualizarla."
            }
            StyledButton {
                objectName: "offlineDatabaseReminderButton"
                text: "Revisar actualización"
                enabled: !window.viewModel.offlineMode
                    && !window.viewModel.operationRunning
                    && !window.viewModel.exportRunning
                onClicked: offlineReminderConfirmation.open()
            }
        }

        SearchConfigurationPage {
            id: searchConfiguration
            window: window // qmllint disable id-shadows-member
            headerHeight: dashboardHeader.height
            stepHeaderHeight: wizardStepHeader.height
            stepHeaderBottomMargin: wizardStepHeader.Layout.bottomMargin
            actionBarHeight: searchActionBar.implicitHeight
            onSelectOfflineDatabaseRequested: offlineDatabaseOpenDialog.open()
            onSaveOfflineDatabaseRequested: offlineDatabaseSaveDialog.open()
        }

        SearchActionBar {
            id: searchActionBar
            visible: window.workflowStep === WorkflowStepper.Filters
            Layout.fillWidth: true
            viewModel: window.viewModel
            windowWidth: window.width
            searchCount: searchConfiguration.searchModel.count
            workflowStep: window.workflowStep
            onSearchRequested: window.requestConfirmation(
                "search", window.viewModel.defaultOutputUrl
            )
            onBaseDistrictRequested: window.startDistrictSuggestions()
        }
    }

    TravelDistrictSuggestionsDialog {
        id: travelDistrictSuggestionsDialog
        host: window
        onApplyRequested: function(codes) {
            if (!searchConfiguration.applySuggestedDistricts(codes))
                return;
            window.returnToSearchConfiguration();
            close();
        }
    }

    MessageDialog {
        id: offlineReminderConfirmation
        objectName: "offlineReminderConfirmation"
        title: "Actualizar base offline"
        text: "¿Deseas descargar nuevamente la base offline? La descarga puede tardar hasta 60 minutos."
        buttons: MessageDialog.Yes | MessageDialog.No
        onAccepted: window.viewModel.updateOfflineDatabase(window.viewModel.offlineDatabaseUrl)
    }

    FileDialog {
        id: offlineDatabaseOpenDialog
        objectName: "offlineDatabaseOpenDialog"
        title: "Seleccionar base offline de EduEscale"
        fileMode: FileDialog.OpenFile
        nameFilters: ["Base de datos EduEscale (*.sqlite3)"]
        onAccepted: {
            if (window.viewModel.selectOfflineDatabase(selectedFile.toString()))
                offlineDatabaseSummaryDialog.open()
        }
    }

    OfflineDatabaseSummaryDialog {
        id: offlineDatabaseSummaryDialog
        viewModel: window.viewModel
    }

    FileDialog {
        id: offlineDatabaseSaveDialog
        objectName: "offlineDatabaseSaveDialog"
        title: "Descargar base de datos de ESCALE"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Base de datos EduEscale (*.sqlite3)"]
        defaultSuffix: "sqlite3"
        currentFile: window.viewModel.defaultOfflineDatabaseUrl
        onAccepted: window.viewModel.updateOfflineDatabase(selectedFile.toString())
    }

    FileDialog {
        id: excelSaveDialog
        objectName: "excelSaveDialog"
        title: "Exportar Excel"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Libro de Excel (*.xlsx)"]
        defaultSuffix: "xlsx"
        currentFile: window.viewModel.defaultOutputUrl
        onAccepted: window.requestConfirmation("excel", selectedFile.toString())
    }

    FileDialog {
        id: pdfSaveDialog
        objectName: "pdfSaveDialog"
        title: "Exportar PDF"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Documento PDF (*.pdf)"]
        defaultSuffix: "pdf"
        currentFile: window.viewModel.defaultPdfOutputUrl
        onAccepted: window.requestConfirmation("pdf", selectedFile.toString())
    }

    FileDialog {
        id: eduEscaleSaveDialog
        objectName: "eduEscaleSaveDialog"
        title: "Exportar .eduescale"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Archivo EduEscale (*.eduescale)"]
        defaultSuffix: "eduescale"
        currentFile: window.viewModel.defaultEduEscaleOutputUrl
        onAccepted: {
            eduEscaleOptionsDialog.outputUrl = selectedFile.toString()
            eduEscaleOptionsDialog.open()
        }
    }

    EduEscaleOptionsDialog {
        id: eduEscaleOptionsDialog
        viewModel: window.viewModel
        onOptionsAccepted: function(outputUrl, password, protectedFile, compressed) {
            window.pendingAction = "eduescale"
            window.pendingOutputUrl = outputUrl
            window.pendingSearches = window.selectedFilterSets()
            window.pendingEduEscaleProtected = protectedFile
            window.pendingEduEscaleCompressed = compressed
            window.pendingEduEscalePassword = password
            Qt.callLater(window.openPendingConfirmation)
        }
    }

    ExportConfirmationDialog {
        id: exportConfirmationDialog
        objectName: "exportConfirmationDialog"
        onConfirmed: {
            if (window.pendingAction === "excel") {
                window.viewModel.exportExcelFile(window.pendingOutputUrl, exportConfirmationDialog.includeGoogleMaps,
                    JSON.stringify(schoolWizardPage.exportOrigin()), exportConfirmationDialog.distanceMethod)
            } else if (window.pendingAction === "pdf") {
                window.viewModel.exportPdfFile(window.pendingOutputUrl, exportConfirmationDialog.includeGoogleMaps,
                    JSON.stringify(schoolWizardPage.exportOrigin()), exportConfirmationDialog.distanceMethod)
            } else if (window.pendingAction === "eduescale") {
                window.viewModel.exportEduEscaleFile(
                        window.pendingOutputUrl,
                        window.pendingEduEscalePassword,
                        window.pendingEduEscaleCompressed,
                        JSON.stringify(schoolWizardPage.exportOrigin())
                )
            }
        }
        onClosed: {
            window.pendingAction = ""
            window.pendingOutputUrl = ""
            window.pendingSearches = []
            window.pendingEduEscalePassword = ""
            window.pendingEduEscaleProtected = false
            window.pendingEduEscaleCompressed = false
        }
    }

    SchoolSearchReviewPage {
        id: schoolWizardReviewPage
        window: window // qmllint disable id-shadows-member
    }
    SchoolSearchResultsPage {
        id: schoolWizardPage
        window: window // qmllint disable id-shadows-member
        onExcelRequested: excelSaveDialog.open()
        onPdfRequested: pdfSaveDialog.open()
        onEduEscaleRequested: eduEscaleSaveDialog.open()
    }

    LogViewerDialog {
        id: logViewerDialog
        viewModel: window.viewModel ? window.viewModel.logViewer : null
    }

    TaskTimingsDialog {
        id: taskTimingsDialog
        viewModel: window.viewModel ? window.viewModel.taskTimings : null
    }

    AnalyticsDialog {
        id: analyticsDialog
        viewModel: window.viewModel
    }

    ExportHistoryDialog {
        id: exportHistoryDialog
        viewModel: window.viewModel
    }

    AboutDialog {
        id: aboutDialog
        viewModel: window.viewModel
    }

    ErrorDialog {
        id: errorDialog
        objectName: "errorDialog"
        hostWindow: window
    }

    readonly property bool dialogOpen: logViewerDialog.visible
        || taskTimingsDialog.visible || analyticsDialog.visible || exportHistoryDialog.visible
        || aboutDialog.visible || errorDialog.visible
        || exportConfirmationDialog.visible || eduEscaleOptionsDialog.visible
        || travelDistrictSuggestionsDialog.visible

    Shortcut {
        objectName: "logsShortcut"
        sequence: "Ctrl+L"
        enabled: !window.dialogOpen
        onActivated: logViewerDialog.open()
    }

    Shortcut {
        objectName: "aboutShortcut"
        sequence: "F1"
        enabled: !window.dialogOpen
        onActivated: aboutDialog.open()
    }

    Shortcut {
        objectName: "exportShortcut"
        sequence: "Ctrl+E"
        enabled: !window.dialogOpen && window.workflowStep === WorkflowStepper.Results
            && window.viewModel.exportsAvailable && !window.viewModel.exportRunning
        onActivated: excelSaveDialog.open()
    }

    Shortcut {
        objectName: "previousStepShortcut"
        sequence: "Alt+Left"
        enabled: !window.dialogOpen
            && (window.workflowStep === WorkflowStepper.Suggestions
                || window.workflowStep === WorkflowStepper.Filters
                || window.workflowStep === WorkflowStepper.Review
                || window.workflowStep === WorkflowStepper.Results)
            && !window.viewModel.operationRunning
        onActivated: {
            if (window.workflowStep === WorkflowStepper.Suggestions)
                window.workflowStep = WorkflowStepper.BaseDistrict
            else if (window.workflowStep === WorkflowStepper.Filters)
                window.startDistrictSuggestions()
            else
                window.returnToSearchConfiguration()
        }
    }

    Connections {
        target: window.viewModel

        function onErrorRaised(title, details) {
            if (schoolWizardPage.visible
                    && (window.workflowStep === WorkflowStepper.Searching
                        || window.workflowStep === WorkflowStepper.Results)) {
                window.schoolWizardErrorTitle = title
                window.schoolWizardErrorDetails = details
                return
            }
            errorDialog.title = title
            errorDialog.details = details
            errorDialog.open()
        }
    }
}
