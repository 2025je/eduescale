import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Maps 1.0

Item {
    id: root
    required property var window
    signal excelRequested()
    signal pdfRequested()
    signal eduEscaleRequested()
    objectName: "schoolWizardPage"
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.bottom: parent.bottom
    anchors.top: parent.top
    anchors.topMargin: window.workflowNavigationBottom + 8
    z: 10
    visible: window.workflowStep >= 2

    function clearSchoolLocations() {
        liveSchoolsMap.clearSchoolLocations()
    }

    Connections {
        target: window.viewModel

        function onSchoolLocationsReceived(locations) {
            liveSchoolsMap.appendSchoolLocations(locations)
        }

        function onSchoolSearchStarted() {
            window.schoolWizardState = "running"
            window.workflowStep = 2
        }

        function onSchoolSearchCompleted() {
            window.schoolWizardState = "completed"
            window.workflowStep = 3
            Qt.callLater(liveSchoolsMap.fitSchoolLocations)
        }

        function onSchoolSearchStopped(reason) {
            window.schoolWizardState = reason
            window.workflowStep = 3
            Qt.callLater(liveSchoolsMap.fitSchoolLocations)
        }
    }

    Rectangle {
        anchors.fill: parent
        color: window.canvasColor
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 10

        RowLayout {
            Layout.fillWidth: true

            Label {
                objectName: "schoolWizardTitle"
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                text: window.workflowStep === 2
                    ? "Paso 3 de 4 · Descarga y mapa"
                    : "Paso 4 de 4 · Resultados"
                color: window.textColor
                font.pixelSize: window.appTitleFontSize
                font.weight: Font.DemiBold
                elide: Text.ElideRight
            }

        }

        Label {
            objectName: "schoolWizardStatusLabel"
            Layout.fillWidth: true
            text: window.workflowStep === 2
                ? window.schoolWizardState === "starting"
                    ? "Preparando la búsqueda..."
                    : window.viewModel.progressMessage
                : window.schoolWizardState === "completed"
                ? window.viewModel.statusText
                : window.schoolWizardState === "cancelled"
                ? "Búsqueda cancelada. El mapa conserva los colegios parciales."
                : window.schoolWizardErrorTitle.length
                ? window.schoolWizardErrorTitle
                : window.viewModel.statusText
            color: window.textColor
            font.weight: Font.DemiBold
            wrapMode: Text.WordWrap
        }

        Label {
            Layout.fillWidth: true
            visible: window.schoolWizardErrorDetails.length > 0
            text: window.schoolWizardErrorDetails
            color: window.mutedTextColor
            wrapMode: Text.WordWrap
        }

        StyledProgressBar {
            objectName: "schoolWizardProgress"
            Layout.fillWidth: true
            visible: window.workflowStep === 2
                && window.viewModel.progressVisible
            from: 0
            to: Math.max(window.viewModel.progressMaximum, 1)
            value: window.viewModel.progressValue
            indeterminate: window.viewModel.progressIndeterminate
        }

        Item {
            id: liveMapArea
            objectName: "liveMapArea"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 300

            DistrictMap {
                id: liveSchoolsMap
                objectName: "liveSchoolsMap"
                anchors.fill: parent
                schoolMode: true
                travelEnabled: true
                autoSuggestTravelDistricts: window.workflowStep === 3
                travelController: window.viewModel.travelTimes.results
                selectedSchoolForTravel: window.selectedSchoolDetails.schoolId !== undefined
                    ? window.selectedSchoolDetails : null
                departmentMetadata: window.viewModel.mapDepartmentMetadata
                provinceMetadata: window.viewModel.mapProvinceMetadata
                districtCodes: window.viewModel.districtCodes
                onDistrictsSuggested: function(suggestions, parameters, controller) {
                    window.showTravelDistrictSuggestions(
                        suggestions, parameters, controller
                    );
                }
                onSchoolSelected: function(schoolId) {
                    var details = window.viewModel.schoolDetails(schoolId)
                    if (details.schoolId)
                        window.selectedSchoolDetails = details
                }
            }

            Label {
                anchors.centerIn: parent
                visible: liveSchoolsMap.mapReady
                    && liveSchoolsMap.schoolPointCount === 0
                    && window.workflowStep === 2
                text: "Los colegios con coordenadas aparecerán aquí mientras se descargan."
                color: window.mutedTextColor
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                width: parent.width - 40
            }

            SchoolDetailsCard {
                id: schoolDetailsCard
                parent: liveSchoolsMap.mapSurfaceItem
                window: root.window
                travelController: liveSchoolsMap.travelController
                travelEnabled: liveSchoolsMap.travelEnabled
                travelHasOrigin: liveSchoolsMap.travelHasOrigin
                travelStraightEnabled: liveSchoolsMap.travelStraightEnabled
                travelRoadEnabled: liveSchoolsMap.travelRoadEnabled
                onCloseRequested: window.selectedSchoolDetails = ({})
            }
        }

        Label {
            objectName: "schoolWizardPointCount"
            Layout.fillWidth: true
            text: liveSchoolsMap.schoolPointCount.toLocaleString()
                + " colegios con coordenadas en el mapa"
            color: window.mutedTextColor
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Item { Layout.fillWidth: true }

            StyledButton {
                objectName: "schoolWizardCancelButton"
                visible: window.workflowStep === 2
                enabled: window.viewModel.scrapeRunning
                    && !window.viewModel.cancelRequested
                text: window.viewModel.cancelRequested
                    ? "Cancelando..." : "Cancelar búsqueda"
                variant: "danger"
                onClicked: window.viewModel.cancelScrape()
            }

            StyledButton {
                objectName: "schoolWizardExcelButton"
                visible: window.workflowStep === 3
                    && window.viewModel.exportsAvailable
                text: "Exportar Excel"
                variant: "secondary"
                onClicked: root.excelRequested()
            }

            StyledButton {
                objectName: "schoolWizardPdfButton"
                visible: window.workflowStep === 3
                    && window.viewModel.exportsAvailable
                text: "Exportar PDF"
                variant: "secondary"
                onClicked: root.pdfRequested()
            }

            StyledButton {
                objectName: "schoolWizardEduEscaleButton"
                visible: window.workflowStep === 3
                    && window.viewModel.exportsAvailable
                text: "Exportar .eduescale"
                variant: "secondary"
                onClicked: root.eduEscaleRequested()
            }

            StyledButton {
                objectName: "schoolWizardCloseButton"
                visible: window.workflowStep === 3
                text: "Volver a búsquedas"
                variant: "primary"
                onClicked: window.returnToSearchConfiguration()
            }
        }
    }
}

