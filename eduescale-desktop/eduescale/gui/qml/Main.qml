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
    width: viewModel.windowWidth
    height: viewModel.windowHeight
    minimumWidth: 560
    minimumHeight: 600
    visible: true
    title: "EduEscale | Buscador de colegios"
    color: canvasColor

    readonly property bool darkTheme: viewModel.darkTheme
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
    property int workflowStep: 0
    property string schoolWizardState: "starting"
    property var selectedSchoolDetails: ({})
    property alias selectedOfflineSchoolDetails: searchConfiguration.selectedOfflineSchoolDetails
    property string schoolWizardErrorTitle: ""
    property string schoolWizardErrorDetails: ""
    readonly property real dashboardHeaderBottom:
        dashboardHeader.y + dashboardHeader.height

    Universal.theme: viewModel.themeMode === "system"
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

    onClosing: {
        viewModel.saveWindowSize(width, height)
        viewModel.shutdown()
    }

    function effectiveDistrictCodes() { return searchConfiguration.effectiveDistrictCodes() }
    function advanceMapLevel() { searchConfiguration.advanceMapLevel() }
    function goBackMapLevel() { searchConfiguration.goBackMapLevel() }
    function updateMapSelection(level, codes) { searchConfiguration.updateMapSelection(level, codes) }
    function clearMapSelection() { searchConfiguration.clearMapSelection() }
    function clearLocationSelection() { searchConfiguration.clearLocationSelection() }
    function hasActiveFilters() { return searchConfiguration.hasActiveFilters() }
    function clearAllFilters() { searchConfiguration.clearAllFilters() }
    function selectedManagement() { return searchConfiguration.selectedManagement() }
    function selectedLevels() { return searchConfiguration.selectedLevels() }
    function addFilterSet() { searchConfiguration.addFilterSet() }
    function selectedFilterSets() { return searchConfiguration.selectedFilterSets() }
    function currentSearchSummary() { return searchConfiguration.currentSearchSummary() }

    function fileNameFromUrl(url) {
        var path = url.split(/[?#]/)[0]
        var fileName = path.substring(path.lastIndexOf("/") + 1)
        return decodeURIComponent(fileName)
    }

    function openPendingConfirmation() {
        var operation = pendingAction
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
        exportConfirmationDialog.includeGoogleMaps = false
        exportConfirmationDialog.open()
    }

    function startSchoolSearch() {
        schoolWizardState = "starting"
        selectedSchoolDetails = ({})
        schoolWizardErrorTitle = ""
        schoolWizardErrorDetails = ""
        schoolWizardPage.clearSchoolLocations()
        workflowStep = 2
        viewModel.startScrape(pendingOutputUrl, pendingSearches)
        if (!viewModel.scrapeRunning && workflowStep === 2)
            workflowStep = 1
    }

    function returnToSearchConfiguration() {
        workflowStep = 0
        selectedSchoolDetails = ({})
        schoolWizardState = "starting"
        schoolWizardErrorTitle = ""
        schoolWizardErrorDetails = ""
    }

    function requestConfirmation(operation, outputUrl) {
        pendingAction = operation
        pendingOutputUrl = outputUrl
        pendingSearches = selectedFilterSets()
        if (operation === "scrape") {
            workflowStep = 1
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
            Layout.leftMargin: 10
            Layout.rightMargin: 10
            Layout.topMargin: 4
            Layout.bottomMargin: 4
            viewModel: window.viewModel
            onLogsRequested: logViewerDialog.open()
            onHistoryRequested: exportHistoryDialog.open()
        }

        Frame {
            id: wizardStepHeader
            objectName: "wizardStepHeader"
            Layout.fillWidth: true
            Layout.leftMargin: 12
            Layout.rightMargin: 12
            Layout.bottomMargin: 0
            visible: window.workflowStep === 0
            padding: 10
            background: Rectangle {
                radius: window.controlRadius
                color: window.primarySubtleColor
                border.color: window.primaryBorderColor
            }

            Label {
                anchors.fill: parent
                text: "Paso 1 de 4 · Configura la búsqueda y agrega los filtros que necesites."
                color: window.primaryEmphasisColor
                wrapMode: Text.WordWrap
                verticalAlignment: Text.AlignVCenter
            }
        }

        SearchConfigurationPage {
            id: searchConfiguration
            window: window
            headerHeight: dashboardHeader.height
            stepHeaderHeight: wizardStepHeader.height
            stepHeaderBottomMargin: wizardStepHeader.Layout.bottomMargin
            actionBarHeight: searchActionBar.implicitHeight
            onSelectOfflineDatabaseRequested: offlineDatabaseOpenDialog.open()
            onSaveOfflineDatabaseRequested: offlineDatabaseSaveDialog.open()
        }

        SearchActionBar {
            id: searchActionBar
            visible: window.workflowStep === 0
            Layout.fillWidth: true
            viewModel: window.viewModel
            windowWidth: window.width
            searchCount: searchConfiguration.searchModel.count
            workflowStep: window.workflowStep
            onScrapeRequested: window.requestConfirmation(
                "scrape", window.viewModel.defaultOutputUrl
            )
        }
    }

    FileDialog {
        id: offlineDatabaseOpenDialog
        objectName: "offlineDatabaseOpenDialog"
        title: "Seleccionar base offline de EduEscale"
        fileMode: FileDialog.OpenFile
        nameFilters: ["Base de datos EduEscale (*.sqlite3)"]
        onAccepted: {
            if (viewModel.selectOfflineDatabase(selectedFile.toString()))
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
        currentFile: viewModel.defaultOfflineDatabaseUrl
        onAccepted: viewModel.updateOfflineDatabase(selectedFile.toString())
    }

    FileDialog {
        id: excelSaveDialog
        objectName: "excelSaveDialog"
        title: "Exportar Excel"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Libro de Excel (*.xlsx)"]
        defaultSuffix: "xlsx"
        currentFile: viewModel.defaultOutputUrl
        onAccepted: window.requestConfirmation("excel", selectedFile.toString())
    }

    FileDialog {
        id: pdfSaveDialog
        objectName: "pdfSaveDialog"
        title: "Exportar PDF"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Documento PDF (*.pdf)"]
        defaultSuffix: "pdf"
        currentFile: viewModel.defaultPdfOutputUrl
        onAccepted: window.requestConfirmation("pdf", selectedFile.toString())
    }

    FileDialog {
        id: eduEscaleSaveDialog
        objectName: "eduEscaleSaveDialog"
        title: "Exportar .eduescale"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Archivo EduEscale (*.eduescale)"]
        defaultSuffix: "eduescale"
        currentFile: viewModel.defaultEduEscaleOutputUrl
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
                viewModel.exportExcelFile(window.pendingOutputUrl, exportConfirmationDialog.includeGoogleMaps)
            } else if (window.pendingAction === "pdf") {
                viewModel.exportPdfFile(window.pendingOutputUrl, exportConfirmationDialog.includeGoogleMaps)
            } else if (window.pendingAction === "eduescale") {
                viewModel.exportEduEscaleFile(
                        window.pendingOutputUrl,
                        window.pendingEduEscalePassword,
                        window.pendingEduEscaleCompressed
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
        window: window
    }
    SchoolSearchResultsPage {
        id: schoolWizardPage
        window: window
        onExcelRequested: excelSaveDialog.open()
        onPdfRequested: pdfSaveDialog.open()
        onEduEscaleRequested: eduEscaleSaveDialog.open()
    }

    LogViewerDialog {
        id: logViewerDialog
        viewModel: window.viewModel ? window.viewModel.logViewer : null
    }

    ExportHistoryDialog {
        id: exportHistoryDialog
        viewModel: window.viewModel
    }

    StyledDialog {
        id: errorDialog
        property string details: ""
        title: "Error"
        modal: true
        anchors.centerIn: parent
        width: Math.min(window.width - 40, 760)
        height: Math.min(window.height - 40, 560)
        standardButtons: Dialog.NoButton
        contentItem: ColumnLayout {
            spacing: 12

            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true

                StyledTextArea {
                    id: errorDetails
                    text: errorDialog.details
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.Wrap
                }
            }

            StyledButton {
                Layout.alignment: Qt.AlignRight
                text: "Cerrar"
                variant: "secondary"
                implicitHeight: window.compactButtonHeight
                font.pixelSize: window.bodyFontSize
                padding: 6
                onClicked: errorDialog.close()
            }
        }
    }

    Connections {
        target: viewModel

        function onErrorRaised(title, details) {
            if (schoolWizardPage.visible && window.workflowStep >= 2) {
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
