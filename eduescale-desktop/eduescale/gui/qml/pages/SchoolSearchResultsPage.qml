pragma ComponentBehavior: Bound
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
    visible: window.workflowStep === WorkflowStepper.BaseDistrict
        || window.workflowStep === WorkflowStepper.Suggestions
        || window.workflowStep === WorkflowStepper.Searching
        || window.workflowStep === WorkflowStepper.Results
    property bool showTable: false
    function saveMapState() { liveSchoolsMap.saveState() }
    function exportOrigin() {
        if (!liveSchoolsMap.travelHasOrigin || !liveSchoolsMap.travelOriginDistrict
                || !liveSchoolsMap.travelOriginCriterion)
            return null
        return {
            nombre: liveSchoolsMap.travelOriginDistrict,
            latitud: liveSchoolsMap.travelLatitude,
            longitud: liveSchoolsMap.travelLongitude,
            criterio: liveSchoolsMap.travelOriginCriterion,
            transporte: liveSchoolsMap.exportTransport
        }
    }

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
        target: root.window.viewModel

        function onSchoolLocationsReceived(locations) {
            liveSchoolsMap.appendSchoolLocations(locations)
        }

        function onSchoolSearchStarted() {
            root.showTable = false
            schoolTableView.selectedRow = -1
            root.window.schoolWizardState = "running"
            root.window.workflowStep = WorkflowStepper.Searching
        }

        function onSchoolSearchCompleted() {
            root.window.schoolWizardState = "completed"
            root.window.workflowStep = WorkflowStepper.Results
            Qt.callLater(liveSchoolsMap.fitSchoolLocations)
        }

        function onSchoolSearchStopped(reason) {
            root.window.schoolWizardState = reason
            root.window.workflowStep = WorkflowStepper.Results
            Qt.callLater(liveSchoolsMap.fitSchoolLocations)
        }
    }

    Rectangle {
        anchors.fill: parent
        color: root.window.canvasColor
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
                text: root.window.workflowStep === WorkflowStepper.BaseDistrict
                    ? "Paso 1 de 4 · Elige el distrito base"
                    : root.window.workflowStep === WorkflowStepper.Suggestions
                    ? "Paso 2 de 4 · Distritos sugeridos"
                    : root.window.workflowStep === WorkflowStepper.Searching
                    ? "Paso 4 de 4 · Búsqueda en curso"
                    : "Paso 4 de 4 · Resultados"
                color: root.window.textColor
                font.pixelSize: root.window.appTitleFontSize
                font.weight: Font.DemiBold
                elide: Text.ElideRight
            }

        }

        Label {
            objectName: "schoolWizardStatusLabel"
            Layout.fillWidth: true
            text: root.window.workflowStep === WorkflowStepper.BaseDistrict
                ? "Elige el distrito base y pulsa «Siguiente» para continuar."
                : root.window.workflowStep === WorkflowStepper.Suggestions
                ? "Revisa los distritos dentro del área de alcance y selecciona los que usarás en los filtros."
                : root.window.workflowStep === WorkflowStepper.Searching
                ? root.window.schoolWizardState === "starting"
                    ? "Preparando la búsqueda..."
                    : root.window.viewModel.progressMessage
                : root.window.schoolWizardState === "completed"
                ? root.window.viewModel.statusText
                : root.window.schoolWizardState === "cancelled"
                ? "Búsqueda cancelada. El mapa conserva los colegios parciales."
                : root.window.schoolWizardErrorTitle.length
                ? root.window.schoolWizardErrorTitle
                : root.window.viewModel.statusText
            color: root.window.textColor
            font.weight: Font.DemiBold
            wrapMode: Text.WordWrap
        }

        Label {
            objectName: "schoolDataQualitySummary"
            Layout.fillWidth: true
            visible: root.window.workflowStep === WorkflowStepper.Searching
                || root.window.workflowStep === WorkflowStepper.Results
                && root.window.schoolWizardState === "completed"
            text: root.window.viewModel.schoolDataQualitySummary
            color: root.window.mutedTextColor
            wrapMode: Text.WordWrap
        }

        Label {
            Layout.fillWidth: true
            visible: root.window.schoolWizardErrorDetails.length > 0
            text: root.window.schoolWizardErrorDetails
            color: root.window.mutedTextColor
            wrapMode: Text.WordWrap
        }

        StyledProgressBar {
            objectName: "schoolWizardProgress"
            Layout.fillWidth: true
            visible: root.window.workflowStep === WorkflowStepper.Searching
                && root.window.viewModel.progressVisible
            from: 0
            to: Math.max(root.window.viewModel.progressMaximum, 1)
            value: root.window.viewModel.progressValue
            indeterminate: root.window.viewModel.progressIndeterminate
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            StyledButton {
                objectName: "schoolViewMapButton"
                visible: root.window.workflowStep === WorkflowStepper.Searching
                    || root.window.workflowStep === WorkflowStepper.Results
                text: "Mapa"
                variant: root.showTable ? "secondary" : "primary"
                onClicked: root.showTable = false
            }

            StyledButton {
                objectName: "schoolViewTableButton"
                visible: root.window.workflowStep === WorkflowStepper.Results
                text: "Tabla (" + schoolTableView.rows.toLocaleString() + ")"
                variant: root.showTable ? "primary" : "secondary"
                onClicked: root.showTable = true
            }

            Item { Layout.fillWidth: true }

            StyledButton {
                objectName: "chooseBaseDistrictButton"
                visible: root.window.workflowStep === WorkflowStepper.BaseDistrict
                    || root.window.workflowStep === WorkflowStepper.Searching
                    || root.window.workflowStep === WorkflowStepper.Results
                enabled: liveSchoolsMap.mapReady
                text: liveSchoolsMap.waitingForTravelOrigin ? "Cancelar selección"
                    : liveSchoolsMap.travelHasOrigin && liveSchoolsMap.travelOriginCriterion
                    ? "Cambiar distrito base" : "Elegir distrito base"
                onClicked: {
                    if (liveSchoolsMap.waitingForTravelOrigin) {
                        liveSchoolsMap.cancelTravelDistrictSelection()
                    } else {
                        root.showTable = false
                        liveSchoolsMap.selectTravelDistrict(true)
                    }
                }

            }
        }

        Label {
            objectName: "baseDistrictStatus"
            Layout.fillWidth: true
            visible: root.window.workflowStep === WorkflowStepper.BaseDistrict
                || root.window.workflowStep === WorkflowStepper.Suggestions
                || liveSchoolsMap.waitingForTravelOrigin
                || (liveSchoolsMap.travelHasOrigin && liveSchoolsMap.travelOriginCriterion.length > 0)
            text: liveSchoolsMap.waitingForTravelOrigin ? "Haz clic dentro de un distrito en el mapa."
                : !liveSchoolsMap.travelHasOrigin || !liveSchoolsMap.travelOriginCriterion
                ? "Pulsa «Elegir distrito base» y haz clic en el mapa."
                : "Distrito base: " + liveSchoolsMap.travelOriginDistrict
                    + " · " + liveSchoolsMap.travelOriginCriterion
                    + (root.window.workflowStep === WorkflowStepper.BaseDistrict
                       ? " Pulsa «Siguiente» para continuar." : "")
            color: root.window.textColor
            wrapMode: Text.WordWrap
        }

        Label {
            objectName: "suggestionsStatus"
            Layout.fillWidth: true
            visible: root.window.workflowStep === WorkflowStepper.Suggestions && text.length > 0
            text: !liveSchoolsMap.travelStraightEnabled && !liveSchoolsMap.travelRoadEnabled
                ? "Activa al menos un área de alcance en las capas del mapa para obtener sugerencias."
                : liveSchoolsMap.travelError || liveSchoolsMap.travelController.status
            color: root.window.mutedTextColor
            wrapMode: Text.WordWrap
        }

        Item {
            id: liveMapArea
            objectName: "liveMapArea"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: root.window.workflowStep === WorkflowStepper.BaseDistrict
                ? 0 : 300

            DistrictMap {
                id: liveSchoolsMap
                stateStore: root.window.viewModel
                objectName: "liveSchoolsMap"
                anchors.fill: parent
                schoolMode: true
                mapLevel: "district"
                travelEnabled: true
                fullscreenContinueVisible: root.window.workflowStep === WorkflowStepper.BaseDistrict
                onFullscreenContinueRequested: root.window.startDistrictSuggestions()
                autoSuggestTravelDistricts: root.window.workflowStep === WorkflowStepper.Suggestions
                    || root.window.workflowStep === WorkflowStepper.Results
                travelController: root.window.viewModel.travelTimes.results
                basemapController: root.window.viewModel.basemap
                selectedSchoolForTravel: root.window.selectedSchoolDetails.schoolId !== undefined
                    ? root.window.selectedSchoolDetails : null
                departmentMetadata: root.window.viewModel.mapDepartmentMetadata
                provinceMetadata: root.window.viewModel.mapProvinceMetadata
                districtCodes: root.window.viewModel.districtCodes
                suggestionsAlert: root.window.travelSuggestionsAlert
                suggestionsCount: root.window.travelDistrictSuggestionModel.count
                onSuggestionsRequested: root.window.openTravelDistrictSuggestions()
                onDistrictsSuggested: function(suggestions, parameters, controller) {
                    root.window.showTravelDistrictSuggestions(
                        suggestions, parameters, controller
                    );
                }
                onSchoolSelected: function(schoolId) {
                    var details = root.window.viewModel.schoolDetails(schoolId)
                    if (details.schoolId)
                        root.window.selectedSchoolDetails = details
                }
            }

            Rectangle {
                id: schoolTablePanel
                objectName: "schoolTablePanel"
                anchors.fill: parent
                visible: root.showTable
                z: 5
                color: root.window.surfaceColor
                border.color: root.window.borderColor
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
                        implicitHeight: Math.round(34 * root.window.textScale)
                        implicitWidth: 100
                        color: root.window.primarySubtleColor
                        Label {
                            anchors.fill: parent
                            anchors.margins: 8
                            text: parent.display
                            color: root.window.primaryEmphasisColor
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
                    model: root.window.viewModel.schoolTable
                    columnWidthProvider: function(column) {
                        return Math.round(root.window.viewModel.schoolTable.columnWidth(column) * root.window.textScale)
                    }
                    rowHeightProvider: function() { return Math.round(32 * root.window.textScale) }
                    Connections {
                        target: root.window
                        function onTextScaleChanged() { schoolTableView.forceLayout() }
                    }
                    ScrollBar.vertical: StyledScrollBar {}
                    ScrollBar.horizontal: StyledScrollBar {}
                    delegate: Rectangle {
                        required property int row
                        required property int column
                        required property string display
                        implicitHeight: Math.round(32 * root.window.textScale)
                        implicitWidth: 100
                        color: row === schoolTableView.selectedRow
                            ? root.window.primarySubtleHoverColor
                            : row === schoolTableView.hoveredRow
                                ? root.window.primarySubtleColor
                                : row % 2 === 0 ? root.window.surfaceColor : root.window.subtleSurfaceColor
                        Label {
                            anchors.fill: parent
                            anchors.leftMargin: 8
                            anchors.rightMargin: 8
                            text: parent.display
                            color: parent.column === 0 && parent.display === "Ver en mapa"
                                ? root.window.primaryColor : root.window.textColor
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
                    color: root.window.mutedTextColor
                }
            }

            Label {
                anchors.centerIn: parent
                visible: liveSchoolsMap.mapReady
                    && liveSchoolsMap.schoolPointCount === 0
                    && root.window.workflowStep === WorkflowStepper.Searching
                text: "Los colegios con coordenadas aparecerán aquí mientras se descargan."
                color: root.window.mutedTextColor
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
            visible: root.window.workflowStep === WorkflowStepper.Searching
                || root.window.workflowStep === WorkflowStepper.Results
            text: liveSchoolsMap.schoolPointCount.toLocaleString()
                + " colegios con coordenadas en el mapa"
            color: root.window.mutedTextColor
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Item { Layout.fillWidth: true }

            StyledButton {
                objectName: "continueFromBaseDistrictButton"
                visible: root.window.workflowStep === WorkflowStepper.BaseDistrict
                enabled: !liveSchoolsMap.waitingForTravelOrigin
                    && !!root.exportOrigin()
                text: "Siguiente"
                variant: "primary"
                onClicked: root.window.startDistrictSuggestions()
            }

            StyledButton {
                objectName: "backToDistrictBaseButton"
                visible: root.window.workflowStep === WorkflowStepper.Suggestions
                text: "Cambiar distrito base"
                onClicked: root.window.workflowStep = WorkflowStepper.BaseDistrict
            }

            StyledButton {
                objectName: "showDistrictSuggestionsButton"
                visible: root.window.workflowStep === WorkflowStepper.Suggestions
                text: "Ver distritos sugeridos"
                onClicked: root.window.openTravelDistrictSuggestions()
                enabled: root.window.travelDistrictSuggestionModel.count > 0
                    || root.window.travelSuggestionsAlert
            }

            StyledButton {
                objectName: "continueToFiltersButton"
                visible: root.window.workflowStep === WorkflowStepper.Suggestions
                text: "Continuar a filtros"
                variant: "primary"
                onClicked: root.window.returnToSearchConfiguration()
            }

            StyledButton {
                objectName: "schoolWizardCancelButton"
                visible: root.window.workflowStep === WorkflowStepper.Searching
                enabled: root.window.viewModel.operationRunning
                    && !root.window.viewModel.cancelRequested
                text: root.window.viewModel.cancelRequested
                    ? "Cancelando..." : "Cancelar búsqueda"
                variant: "danger"
                onClicked: root.window.viewModel.cancelOperation()
            }

            StyledButton {
                objectName: "schoolWizardExcelButton"
                visible: root.window.workflowStep === WorkflowStepper.Results
                    && root.window.viewModel.exportsAvailable
                text: "Exportar Excel"
                variant: "secondary"
                onClicked: root.excelRequested()
            }

            StyledButton {
                objectName: "schoolWizardPdfButton"
                visible: root.window.workflowStep === WorkflowStepper.Results
                    && root.window.viewModel.exportsAvailable
                text: "Exportar PDF"
                variant: "secondary"
                onClicked: root.pdfRequested()
            }

            StyledButton {
                objectName: "schoolWizardEduEscaleButton"
                visible: root.window.workflowStep === WorkflowStepper.Results
                    && root.window.viewModel.exportsAvailable
                text: "Exportar .eduescale"
                variant: "secondary"
                onClicked: root.eduEscaleRequested()
            }

            StyledButton {
                objectName: "schoolWizardCloseButton"
                visible: root.window.workflowStep === WorkflowStepper.Results
                text: "Volver a búsquedas"
                variant: "primary"
                onClicked: root.window.returnToSearchConfiguration()
            }
        }
    }
}

