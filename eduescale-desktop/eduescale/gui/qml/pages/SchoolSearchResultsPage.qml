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
    property bool showTable: false
    function saveMapState() { liveSchoolsMap.saveState() }

    function openSchool(row) {
        var details = window.viewModel.schoolDetails(
            window.viewModel.schoolTable.schoolIdAt(row)
        )
        if (!details.schoolId)
            return
        window.selectedSchoolDetails = details
        showTable = false
        liveSchoolsMap.focusSchool(details.longitud, details.latitud)
    }

    function clearSchoolLocations() {
        liveSchoolsMap.clearSchoolLocations()
    }

    Connections {
        target: window.viewModel

        function onSchoolLocationsReceived(locations) {
            liveSchoolsMap.appendSchoolLocations(locations)
        }

        function onSchoolSearchStarted() {
            root.showTable = false
            schoolTableView.selectedRow = -1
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

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            StyledButton {
                objectName: "schoolViewMapButton"
                text: "Mapa"
                variant: root.showTable ? "secondary" : "primary"
                onClicked: root.showTable = false
            }

            StyledButton {
                objectName: "schoolViewTableButton"
                text: "Tabla (" + schoolTableView.rows.toLocaleString() + ")"
                variant: root.showTable ? "primary" : "secondary"
                onClicked: root.showTable = true
            }

            Item { Layout.fillWidth: true }
        }

        Item {
            id: liveMapArea
            objectName: "liveMapArea"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 300

            DistrictMap {
                id: liveSchoolsMap
                stateStore: window.viewModel
                objectName: "liveSchoolsMap"
                anchors.fill: parent
                schoolMode: true
                travelEnabled: true
                autoSuggestTravelDistricts: window.workflowStep === 3
                travelController: window.viewModel.travelTimes.results
                basemapController: window.viewModel.basemap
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

            Rectangle {
                id: schoolTablePanel
                objectName: "schoolTablePanel"
                anchors.fill: parent
                visible: root.showTable
                z: 5
                color: window.surfaceColor
                border.color: window.borderColor
                radius: 6
                clip: true

                HorizontalHeaderView {
                    id: schoolTableHeader
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 1
                    syncView: schoolTableView
                    clip: true
                    delegate: Rectangle {
                        required property string display
                        implicitHeight: 34
                        implicitWidth: 100
                        color: window.primarySubtleColor
                        Label {
                            anchors.fill: parent
                            anchors.margins: 8
                            text: parent.display
                            color: window.primaryEmphasisColor
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                            verticalAlignment: Text.AlignVCenter
                        }
                    }
                }

                TableView {
                    id: schoolTableView
                    objectName: "schoolTableView"
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: schoolTableHeader.bottom
                    anchors.bottom: parent.bottom
                    anchors.margins: 1
                    clip: true
                    property int hoveredRow: -1
                    property int selectedRow: -1
                    boundsBehavior: Flickable.StopAtBounds
                    model: window.viewModel.schoolTable
                    columnWidthProvider: function(column) {
                        return window.viewModel.schoolTable.columnWidth(column)
                    }
                    rowHeightProvider: function() { return 32 }
                    ScrollBar.vertical: StyledScrollBar {}
                    ScrollBar.horizontal: StyledScrollBar {}
                    delegate: Rectangle {
                        required property int row
                        required property int column
                        required property string display
                        implicitHeight: 32
                        implicitWidth: 100
                        color: row === schoolTableView.selectedRow
                            ? window.primarySubtleHoverColor
                            : row === schoolTableView.hoveredRow
                                ? window.primarySubtleColor
                                : row % 2 === 0 ? window.surfaceColor : window.subtleSurfaceColor
                        Label {
                            anchors.fill: parent
                            anchors.leftMargin: 8
                            anchors.rightMargin: 8
                            text: parent.display
                            color: parent.column === 0 && parent.display === "Ver en mapa"
                                ? window.primaryColor : window.textColor
                            font.underline: parent.column === 0
                                && parent.display === "Ver en mapa"
                            elide: Text.ElideRight
                            verticalAlignment: Text.AlignVCenter
                        }
                        MouseArea {
                            id: rowArea
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onContainsMouseChanged: {
                                if (containsMouse)
                                    schoolTableView.hoveredRow = parent.row
                                else if (schoolTableView.hoveredRow === parent.row)
                                    schoolTableView.hoveredRow = -1
                            }
                            onClicked: {
                                schoolTableView.selectedRow = parent.row
                                root.openSchool(parent.row)
                            }
                        }
                    }
                }

                Label {
                    objectName: "schoolTableEmptyLabel"
                    anchors.centerIn: parent
                    visible: schoolTableView.rows === 0
                    text: "Aún no hay colegios para mostrar."
                    color: window.mutedTextColor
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

