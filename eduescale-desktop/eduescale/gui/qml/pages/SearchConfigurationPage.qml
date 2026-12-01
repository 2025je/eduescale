import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Maps 1.0
import EduEscale.Gui.Panels 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

ScrollView {
    id: filterScrollView

    required property var window
    readonly property var viewModel: window.viewModel
    required property real headerHeight
    required property real stepHeaderHeight
    required property real stepHeaderBottomMargin
    required property real actionBarHeight
    property string filterNotice: ""
    property var selectedOfflineSchoolDetails: ({})
    property alias mapLevel: mapSelection.level
    property alias selectedDepartmentCodes: mapSelection.departmentCodes
    property alias selectedProvinceCodes: mapSelection.provinceCodes
    property alias selectedDistrictCodes: mapSelection.districtCodes
    property alias searchModel: filterSetsModel
    signal selectOfflineDatabaseRequested
    signal saveOfflineDatabaseRequested

    ListModel {
        id: filterSetsModel
        objectName: "filterSetsModel"
    }

    MapSelectionState {
        id: mapSelection
    }

    function effectiveDistrictCodes() {
        if (locationTabs.currentIndex === 1) {
            return viewModel.effectiveDistrictCodes(departmentCombo.currentValue ? [String(departmentCombo.currentValue)] : [], provinceCombo.currentValue ? [String(provinceCombo.currentValue)] : [], districtCombo.currentValue ? [String(districtCombo.currentValue)] : []);
        }
        return viewModel.effectiveDistrictCodes(selectedDepartmentCodes, selectedProvinceCodes, selectedDistrictCodes);
    }

    function advanceMapLevel() {
        if (mapSelection.advance())
            filterNotice = "";
    }

    function goBackMapLevel() {
        mapSelection.goBack();
        filterNotice = "";
    }

    function updateMapSelection(level, codes) {
        if (!mapSelection.update(level, codes)) {
            filterNotice = "La selección del mapa no coincide con el nivel actual.";
            return;
        }
        filterNotice = "";
    }

    function clearMapSelection() {
        mapSelection.clear();
        filterNotice = "";
    }

    function clearLocationSelection() {
        clearMapSelection();
        departmentCombo.currentIndex = 0;
        provinceCombo.currentIndex = 0;
        districtCombo.currentIndex = 0;
        viewModel.selectRegion("");
    }

    function applySuggestedDistricts(codes) {
        if (!codes || typeof codes.length !== "number" || codes.length === 0) {
            filterNotice = "No hay distritos sugeridos para seleccionar.";
            return false;
        }
        var uniqueCodes = [];
        var departmentCodes = [];
        var provinceCodes = [];
        for (var index = 0; index < codes.length; index++) {
            var code = String(codes[index]);
            var properties = viewModel.mapDistrictProperties(code);
            if (!properties) {
                filterNotice = "No se encontró la información de uno de los distritos sugeridos.";
                return false;
            }
            if (uniqueCodes.indexOf(code) < 0) {
                uniqueCodes.push(code);
                if (departmentCodes.indexOf(properties.departmentCode) < 0)
                    departmentCodes.push(properties.departmentCode);
                if (provinceCodes.indexOf(properties.provinceCode) < 0)
                    provinceCodes.push(properties.provinceCode);
            }
        }

        locationTabs.currentIndex = 0;
        clearLocationSelection();
        if (!mapSelection.update("department", departmentCodes)
                || !mapSelection.advance()
                || !mapSelection.update("province", provinceCodes)
                || !mapSelection.advance()
                || !mapSelection.update("district", uniqueCodes)) {
            clearMapSelection();
            filterNotice = "No se pudo aplicar la selección de distritos sugeridos.";
            return false;
        }
        filterNotice = uniqueCodes.length + " distritos seleccionados. Pulsa «Agregar búsqueda» para usarlos como filtro.";
        return true;
    }

    function hasActiveFilters() {
        return filterSetsModel.count > 0 || mapLevel !== "department" || selectedDepartmentCodes.length > 0 || selectedProvinceCodes.length > 0 || selectedDistrictCodes.length > 0 || departmentCombo.currentValue || provinceCombo.currentValue || districtCombo.currentValue || publicManagement.checked || publicConventionManagement.checked || privateManagement.checked || initialLevel.checked || primaryLevel.checked || secondaryLevel.checked || alternativeLevel.checked || specialLevel.checked || pedagogicalLevel.checked || artisticLevel.checked || technologicalLevel.checked || cetproLevel.checked;
    }

    function clearAllFilters() {
        filterSetsModel.clear();
        clearLocationSelection();
        publicManagement.checked = false;
        publicConventionManagement.checked = false;
        privateManagement.checked = false;
        initialLevel.checked = false;
        primaryLevel.checked = false;
        secondaryLevel.checked = false;
        alternativeLevel.checked = false;
        specialLevel.checked = false;
        pedagogicalLevel.checked = false;
        artisticLevel.checked = false;
        technologicalLevel.checked = false;
        cetproLevel.checked = false;
        filterNotice = "";
    }

    function selectedManagement() {
        var selected = [];
        if (publicManagement.checked)
            selected.push("publica_directa");
        if (publicConventionManagement.checked)
            selected.push("publica_convenio");
        if (privateManagement.checked)
            selected.push("privada");
        return selected.join(",");
    }

    function selectedLevels() {
        var selected = [];
        if (initialLevel.checked)
            selected.push("inicial");
        if (primaryLevel.checked)
            selected.push("primaria");
        if (secondaryLevel.checked)
            selected.push("secundaria");
        if (alternativeLevel.checked)
            selected.push("basica_alternativa");
        if (specialLevel.checked)
            selected.push("educacion_especial");
        if (pedagogicalLevel.checked)
            selected.push("superior_pedagogica");
        if (artisticLevel.checked)
            selected.push("superior_artistica");
        if (technologicalLevel.checked)
            selected.push("superior_tecnologica");
        if (cetproLevel.checked)
            selected.push("cetpro");
        return selected.join(",");
    }

    function addFilterSet() {
        var selectedCodes = effectiveDistrictCodes();
        if (!selectedCodes.length)
            selectedCodes.push("");

        var added = 0;
        var duplicates = 0;
        for (var codeIndex = 0; codeIndex < selectedCodes.length; codeIndex++) {
            var districtCode = selectedCodes[codeIndex];
            var properties = districtCode ? viewModel.mapDistrictProperties(districtCode) : null;
            if (districtCode && !properties) {
                filterNotice = "No se encontró la información de uno de los distritos seleccionados.";
                return;
            }
            var filterSet = {
                name: "Búsqueda " + (filterSetsModel.count + 1),
                regionCode: "",
                provinceCode: "",
                districtCode: districtCode,
                regionLabel: properties ? properties.department : "",
                provinceLabel: properties ? properties.province : "",
                districtLabel: properties ? properties.district : "Todos los distritos",
                management: selectedManagement(),
                level: selectedLevels()
            };
            var key = viewModel.savedSearchKey(filterSet);
            var alreadyAdded = false;
            for (var index = 0; index < filterSetsModel.count; index++) {
                if (viewModel.savedSearchKey(filterSetsModel.get(index)) === key) {
                    alreadyAdded = true;
                    break;
                }
            }
            if (alreadyAdded) {
                duplicates++;
                continue;
            }
            filterSetsModel.append(filterSet);
            added++;
        }

        if (!added) {
            filterNotice = "Esta combinación ya está en Mis búsquedas.";
        } else if (duplicates) {
            filterNotice = "Se agregaron " + added + " distritos; " + duplicates + " combinaciones repetidas se omitieron.";
        } else {
            filterNotice = "";
        }
    }

    function selectedFilterSets() {
        var filterSets = [];
        for (var index = 0; index < filterSetsModel.count; index++) {
            var filterSet = filterSetsModel.get(index);
            filterSets.push({
                name: filterSet.name,
                region_code: filterSet.regionCode,
                province_code: filterSet.provinceCode,
                district_code: filterSet.districtCode,
                department: filterSet.regionLabel || null,
                province: filterSet.provinceLabel || null,
                district: filterSet.districtCode ? filterSet.districtLabel : null,
                management: filterSet.management,
                level: filterSet.level
            });
        }
        return filterSets;
    }

    function currentSearchSummary() {
        var summary = [];
        for (var index = 0; index < filterSetsModel.count; index++) {
            var search = filterSetsModel.get(index);
            var location = [];
            if (search.regionLabel)
                location.push(search.regionLabel);
            if (search.provinceLabel)
                location.push(search.provinceLabel);
            if (search.districtCode)
                location.push(search.districtLabel);
            if (!location.length)
                location.push("Todo el Perú");
            summary.push(search.name + ": " + location.join(" / ") + " · Gestión: " + search.management.replace(/,/g, ", ") + " · Nivel: " + search.level.replace(/,/g, ", "));
        }
        return summary.join("\n");
    }

    objectName: "filterScrollView"
    Layout.fillWidth: true
    Layout.fillHeight: true
    Layout.leftMargin: 12
    Layout.rightMargin: 12
    Layout.bottomMargin: 8
    Layout.preferredHeight: Math.min(pageContent.implicitHeight + padding * 2, Math.max(160, window.contentItem.height - headerHeight - stepHeaderHeight - stepHeaderBottomMargin - 20 - actionBarHeight - 8))
    padding: 8
    clip: true
    contentWidth: availableWidth
    contentHeight: pageContent.height
    ScrollBar.vertical: StyledScrollBar {
        objectName: "pageVerticalScrollBar"
        anchors.right: parent.right
        policy: ScrollBar.AsNeeded
        visible: filterScrollView.contentHeight > filterScrollView.availableHeight + 1
        interactive: true
        width: 12
    }

    ColumnLayout {
        id: pageContent
        width: filterScrollView.availableWidth
        height: Math.max(implicitHeight, filterScrollView.availableHeight)
        spacing: 10

        GridLayout {
            id: searchWorkspace
            objectName: "searchWorkspace"
            Layout.fillWidth: true
            Layout.fillHeight: true
            columns: window.width < 1100 ? 1 : 2
            columnSpacing: 12
            rowSpacing: 12

            Frame {
                id: criteriaCard
                objectName: "criteriaCard"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredWidth: searchWorkspace.columns === 2 ? filterScrollView.availableWidth * 0.66 : filterScrollView.availableWidth
                padding: 14
                background: Rectangle {
                    radius: window.cardRadius
                    color: window.surfaceColor
                    border.width: 1
                    border.color: window.borderColor
                }

                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8

                    Label {
                        text: "Ubicación y criterios"
                        color: window.textColor
                        font.pixelSize: window.sectionTitleFontSize
                        font.weight: Font.DemiBold
                    }

                    GridLayout {
                        id: filterGrid
                        objectName: "filterGrid"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        columns: window.width < 720 ? 1 : 2
                        columnSpacing: 12
                        rowSpacing: 6

                        ColumnLayout {
                            id: locationSelector
                            objectName: "locationSelector"
                            Layout.column: 0
                            Layout.row: 0
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Layout.maximumHeight: filterGrid.columns === 2 ? Math.max(400, filterScrollView.availableHeight - 50) : 16777215
                            Layout.alignment: Qt.AlignTop
                            spacing: 8

                            TabBar {
                                id: locationTabs
                                objectName: "locationTabs"
                                Layout.fillWidth: true
                                enabled: !viewModel.scrapeRunning
                                padding: 4
                                spacing: 2
                                background: Rectangle {
                                    radius: window.controlRadius
                                    color: EduStyle.Style.tabTrackColor
                                    border.width: 1
                                    border.color: window.borderColor
                                }

                                StyledTabButton {
                                    id: mapLocationTabButton
                                    objectName: "mapLocationTab"
                                    labelObjectName: "mapLocationTabLabel"
                                    indicatorObjectName: "mapLocationTabIndicator"
                                    text: "Mapa"
                                    width: (locationTabs.availableWidth - locationTabs.spacing) / 2
                                }
                                StyledTabButton {
                                    id: comboLocationTabButton
                                    objectName: "comboLocationTab"
                                    labelObjectName: "comboLocationTabLabel"
                                    indicatorObjectName: "comboLocationTabIndicator"
                                    text: "Por ubicación"
                                    width: (locationTabs.availableWidth - locationTabs.spacing) / 2
                                }
                            }

                            StackLayout {
                                id: locationPages
                                objectName: "locationPages"
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                Layout.minimumHeight: 300
                                Layout.preferredHeight: 310
                                currentIndex: locationTabs.currentIndex

                                ColumnLayout {
                                    id: mapSelectionPage
                                    objectName: "mapSelectionPage"
                                    Layout.fillHeight: true
                                    spacing: 8

                                    RowLayout {
                                        objectName: "mapNavigation"
                                        Layout.fillWidth: true
                                        Label {
                                            id: mapLevelLabel
                                            objectName: "mapLevelLabel"
                                            Layout.fillWidth: true
                                            color: window.textColor
                                            font.weight: Font.DemiBold
                                            text: filterScrollView.mapLevel === "department" ? "Paso 1 de 3 · Departamentos" : filterScrollView.mapLevel === "province" ? "Paso 2 de 3 · Provincias" : "Paso 3 de 3 · Distritos"
                                        }
                                        StyledButton {
                                            objectName: "mapBackButton"
                                            variant: "secondary"
                                            text: "Volver"
                                            implicitHeight: window.compactButtonHeight
                                            font.pixelSize: window.bodyFontSize
                                            padding: 6
                                            visible: filterScrollView.mapLevel !== "department"
                                            enabled: !viewModel.scrapeRunning
                                            onClicked: filterScrollView.goBackMapLevel()
                                        }
                                        StyledButton {
                                            objectName: "mapAdvanceButton"
                                            labelObjectName: "mapAdvanceButtonLabel"
                                            variant: "secondary"
                                            text: filterScrollView.mapLevel === "department" ? "Ver provincias" : "Ver distritos"
                                            implicitHeight: window.compactButtonHeight
                                            font.pixelSize: window.bodyFontSize
                                            padding: 6
                                            visible: filterScrollView.mapLevel !== "district"
                                            enabled: !viewModel.scrapeRunning && (filterScrollView.mapLevel === "department" ? filterScrollView.selectedDepartmentCodes.length > 0 : filterScrollView.selectedProvinceCodes.length > 0)
                                            onClicked: filterScrollView.advanceMapLevel()
                                        }
                                    }

                                    DistrictMap {
                                        id: districtMap
                                        objectName: "districtMap"
                                        schoolOverlayControl: viewModel.dataSource === "offline"
                                        schoolOverlay: viewModel.dataSource === "offline" && districtMap.schoolLocationsVisible
                                        travelEnabled: viewModel.dataSource === "offline"
                                        autoSuggestTravelDistricts: viewModel.dataSource === "offline"
                                        travelController: viewModel.travelTimes.offline
                                        selectedSchoolForTravel: filterScrollView.selectedOfflineSchoolDetails.schoolId !== undefined ? filterScrollView.selectedOfflineSchoolDetails : null
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        Layout.minimumHeight: 250
                                        Layout.preferredHeight: 300
                                        enabled: !viewModel.scrapeRunning
                                        mapLevel: filterScrollView.mapLevel
                                        parentCodes: filterScrollView.mapLevel === "province" ? filterScrollView.selectedDepartmentCodes : filterScrollView.mapLevel === "district" ? filterScrollView.selectedProvinceCodes : []
                                        selectionCodes: filterScrollView.mapLevel === "department" ? filterScrollView.selectedDepartmentCodes : filterScrollView.mapLevel === "province" ? filterScrollView.selectedProvinceCodes : filterScrollView.selectedDistrictCodes
                                        departmentMetadata: viewModel.mapDepartmentMetadata
                                        provinceMetadata: viewModel.mapProvinceMetadata
                                        districtCodes: viewModel.districtCodes
                                        onSelectedCodesChanged: filterScrollView.filterNotice = ""
                                        onDistrictsSuggested: function (
                                            suggestions, parameters, controller
                                        ) {
                                            window.showTravelDistrictSuggestions(
                                                suggestions, parameters, controller
                                            );
                                        }
                                        onMapSelectionChanged: function (level, codes) {
                                            filterScrollView.updateMapSelection(level, codes);
                                        }
                                        onSchoolSelected: function (schoolId) {
                                            var details = viewModel.offlineSchoolDetails(schoolId);
                                            if (details.schoolId)
                                                filterScrollView.selectedOfflineSchoolDetails = details;
                                        }
                                        onOfflineSchoolVisibilityChanged: function (visible) {
                                            viewModel.setOfflineMapVisible(visible);
                                        }
                                        Component.onCompleted: Qt.callLater(function () {
                                            viewModel.setOfflineMapVisible(districtMap.schoolLocationsVisible);
                                        })
                                    }

                                    Loader {
                                        id: offlineDetailsLoader
                                        property var ownerWindow: window
                                        parent: districtMap.mapSurfaceItem
                                        anchors.fill: parent
                                        z: 3
                                        active: filterScrollView.selectedOfflineSchoolDetails.schoolId !== undefined
                                        sourceComponent: Item {
                                            SchoolDetailsCard {
                                                objectName: "offlineSchoolDetailsCard"
                                                window: offlineDetailsLoader.ownerWindow
                                                schoolDetails: filterScrollView.selectedOfflineSchoolDetails
                                                travelController: districtMap.travelController
                                                travelEnabled: districtMap.travelEnabled
                                                travelHasOrigin: districtMap.travelHasOrigin
                                                travelStraightEnabled: districtMap.travelStraightEnabled
                                                travelRoadEnabled: districtMap.travelRoadEnabled
                                                onCloseRequested: filterScrollView.selectedOfflineSchoolDetails = ({})
                                            }
                                        }
                                    }
                                }

                                ColumnLayout {
                                    id: comboSelectionPage
                                    objectName: "comboSelectionPage"
                                    spacing: 12

                                    StyledComboBox {
                                        id: departmentCombo
                                        objectName: "departmentCombo"
                                        Layout.fillWidth: true
                                        model: viewModel.regions
                                        textRole: "label"
                                        valueRole: "code"
                                        enabled: viewModel.regionsEnabled && !viewModel.scrapeRunning
                                        onActivated: function (index) {
                                            viewModel.selectRegion(currentValue);
                                            provinceCombo.currentIndex = 0;
                                            districtCombo.currentIndex = 0;
                                            filterScrollView.filterNotice = "";
                                        }
                                    }
                                    StyledComboBox {
                                        id: provinceCombo
                                        objectName: "provinceCombo"
                                        Layout.fillWidth: true
                                        model: viewModel.provinces
                                        textRole: "label"
                                        valueRole: "code"
                                        enabled: viewModel.provincesEnabled && !viewModel.scrapeRunning
                                        onActivated: function (index) {
                                            viewModel.selectProvince(currentValue);
                                            districtCombo.currentIndex = 0;
                                            filterScrollView.filterNotice = "";
                                        }
                                    }
                                    StyledComboBox {
                                        id: districtCombo
                                        objectName: "districtCombo"
                                        Layout.fillWidth: true
                                        model: viewModel.districts
                                        textRole: "label"
                                        valueRole: "code"
                                        enabled: viewModel.districtsEnabled && !viewModel.scrapeRunning
                                        onActivated: filterScrollView.filterNotice = ""
                                    }
                                    Item {
                                        Layout.fillHeight: true
                                    }
                                }
                            }
                        }
                        ColumnLayout {
                            objectName: "selectionControls"
                            Layout.column: filterGrid.columns === 2 ? 1 : 0
                            Layout.row: filterGrid.columns === 2 ? 0 : 1
                            Layout.fillWidth: filterGrid.columns === 1
                            Layout.fillHeight: true
                            Layout.preferredWidth: filterGrid.columns === 2 ? 260 : filterGrid.width
                            Layout.minimumWidth: filterGrid.columns === 2 ? 260 : 0
                            Layout.maximumWidth: filterGrid.columns === 2 ? 260 : 16777215
                            Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                            spacing: 2

                            Label {
                                objectName: "selectedDistrictCountLabel"
                                Layout.fillWidth: true
                                Layout.maximumWidth: filterGrid.columns === 2 ? 260 : 16777215
                                color: window.mutedTextColor
                                wrapMode: Text.WordWrap
                                text: {
                                    var count = filterScrollView.effectiveDistrictCodes().length;
                                    return count ? count + " distritos" : "Todo el Perú";
                                }
                            }
                            StyledButton {
                                id: mapClearButton
                                objectName: "mapClearButton"
                                labelObjectName: "mapClearButtonLabel"
                                variant: "secondary"
                                Layout.fillWidth: true
                                Layout.maximumWidth: filterGrid.columns === 2 ? 260 : 16777215
                                implicitHeight: window.compactButtonHeight
                                font.pixelSize: window.bodyFontSize
                                padding: 6
                                text: "Limpiar selección"
                                enabled: (filterScrollView.mapLevel !== "department" || filterScrollView.selectedDepartmentCodes.length > 0 || filterScrollView.selectedProvinceCodes.length > 0 || filterScrollView.selectedDistrictCodes.length > 0 || departmentCombo.currentValue || provinceCombo.currentValue || districtCombo.currentValue) && !viewModel.scrapeRunning
                                onClicked: filterScrollView.clearLocationSelection()
                            }

                            Label {
                                text: "Gestión"
                                color: window.mutedTextColor
                                font.weight: Font.Medium
                            }
                            Flow {
                                Layout.fillWidth: true
                                Layout.maximumWidth: filterGrid.columns === 2 ? 260 : 16777215
                                spacing: 4
                                StyledCheckBox {
                                    id: publicManagement
                                    objectName: "publicManagement"
                                    text: "Pública"
                                    enabled: !viewModel.scrapeRunning
                                    onToggled: filterScrollView.filterNotice = ""
                                }
                                StyledCheckBox {
                                    id: publicConventionManagement
                                    objectName: "publicConventionManagement"
                                    text: "Parroquial"
                                    enabled: !viewModel.scrapeRunning
                                    onToggled: filterScrollView.filterNotice = ""
                                }
                                StyledCheckBox {
                                    id: privateManagement
                                    objectName: "privateManagement"
                                    text: "Privada"
                                    enabled: !viewModel.scrapeRunning
                                    onToggled: filterScrollView.filterNotice = ""
                                }
                            }

                            Label {
                                text: "Nivel educativo"
                                color: window.mutedTextColor
                                font.weight: Font.Medium
                            }
                            Flow {
                                Layout.fillWidth: true
                                Layout.maximumWidth: filterGrid.columns === 2 ? 260 : 16777215
                                spacing: 4
                                StyledCheckBox {
                                    id: initialLevel
                                    objectName: "initialLevel"
                                    text: "Inicial"
                                    enabled: !viewModel.scrapeRunning
                                    onToggled: filterScrollView.filterNotice = ""
                                }
                                StyledCheckBox {
                                    id: primaryLevel
                                    objectName: "primaryLevel"
                                    text: "Primaria"
                                    enabled: !viewModel.scrapeRunning
                                    onToggled: filterScrollView.filterNotice = ""
                                }
                                StyledCheckBox {
                                    id: secondaryLevel
                                    objectName: "secondaryLevel"
                                    text: "Secundaria"
                                    enabled: !viewModel.scrapeRunning
                                    onToggled: filterScrollView.filterNotice = ""
                                }
                                StyledCheckBox {
                                    id: alternativeLevel
                                    objectName: "alternativeLevel"
                                    text: "Básica Alternativa"
                                    enabled: !viewModel.scrapeRunning
                                    onToggled: filterScrollView.filterNotice = ""
                                }
                                StyledCheckBox {
                                    id: specialLevel
                                    objectName: "specialLevel"
                                    text: "Educación Especial"
                                    enabled: !viewModel.scrapeRunning
                                    onToggled: filterScrollView.filterNotice = ""
                                }
                                StyledCheckBox {
                                    id: pedagogicalLevel
                                    objectName: "pedagogicalLevel"
                                    text: "Superior Pedagógica"
                                    enabled: !viewModel.scrapeRunning
                                    onToggled: filterScrollView.filterNotice = ""
                                }
                                StyledCheckBox {
                                    id: artisticLevel
                                    objectName: "artisticLevel"
                                    text: "Superior Artística"
                                    enabled: !viewModel.scrapeRunning
                                    onToggled: filterScrollView.filterNotice = ""
                                }
                                StyledCheckBox {
                                    id: technologicalLevel
                                    objectName: "technologicalLevel"
                                    text: "Superior Tecnológica"
                                    enabled: !viewModel.scrapeRunning
                                    onToggled: filterScrollView.filterNotice = ""
                                }
                                StyledCheckBox {
                                    id: cetproLevel
                                    objectName: "cetproLevel"
                                    text: "CETPRO"
                                    enabled: !viewModel.scrapeRunning
                                    onToggled: filterScrollView.filterNotice = ""
                                }
                            }

                            Label {
                                Layout.fillWidth: true
                                Layout.maximumWidth: filterGrid.columns === 2 ? 260 : 16777215
                                text: "Límites INEI 2023; Alto Trujillo y Santa Rosa de Loreto son aproximados."
                                color: window.mutedTextColor
                                wrapMode: Text.WordWrap
                                font.pixelSize: window.captionFontSize
                            }

                            Label {
                                objectName: "searchHelpText"
                                Layout.fillWidth: true
                                Layout.maximumWidth: filterGrid.columns === 2 ? 260 : 16777215
                                text: filterScrollView.filterNotice.length ? filterScrollView.filterNotice : "Selecciona ubicación, gestión y nivel educativo."
                                color: window.mutedTextColor
                                wrapMode: Text.WordWrap
                                font.pixelSize: window.smallFontSize
                            }

                            StyledButton {
                                id: addFilterSetButton
                                objectName: "addFilterSetButton"
                                labelObjectName: "addFilterSetButtonLabel"
                                variant: "primary"
                                Layout.fillWidth: true
                                Layout.maximumWidth: filterGrid.columns === 2 ? 260 : 16777215
                                implicitHeight: window.actionButtonHeight
                                font.pixelSize: window.bodyFontSize
                                padding: 8
                                text: "Agregar búsqueda"
                                enabled: !viewModel.scrapeRunning && filterScrollView.selectedManagement().length > 0 && filterScrollView.selectedLevels().length > 0
                                onClicked: filterScrollView.addFilterSet()
                            }

                            StyledButton {
                                objectName: "clearAllFiltersButton"
                                variant: "secondary"
                                Layout.fillWidth: true
                                Layout.maximumWidth: filterGrid.columns === 2 ? 260 : 16777215
                                implicitHeight: window.actionButtonHeight
                                font.pixelSize: window.bodyFontSize
                                padding: 8
                                text: "Limpiar todos los filtros"
                                Accessible.name: "Limpiar todos los filtros"
                                enabled: !viewModel.scrapeRunning && filterScrollView.hasActiveFilters()
                                onClicked: filterScrollView.clearAllFilters()
                            }
                        }
                    }
                }
            }

            ColumnLayout {
                id: searchSidebar
                objectName: "searchSidebar"
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                Layout.preferredWidth: searchWorkspace.columns === 2 ? filterScrollView.availableWidth * 0.34 : filterScrollView.availableWidth
                spacing: 8

                SavedSearchesPanel {
                    id: searchesCard
                    Layout.fillWidth: true
                    viewModel: window.viewModel
                    searchModel: filterSetsModel
                    windowHeight: window.height
                    scrapeRunning: window.viewModel ? window.viewModel.scrapeRunning : false
                    filterNotice: filterScrollView.filterNotice
                }
            }
        }
    }
    DataSourcePanel {
        parent: searchSidebar
        viewModel: filterScrollView.viewModel
        windowWidth: window.width
        workflowStep: window.workflowStep
        onSelectOfflineDatabaseRequested: filterScrollView.selectOfflineDatabaseRequested()
        onSaveOfflineDatabaseRequested: filterScrollView.saveOfflineDatabaseRequested()
    }

    Connections {
        target: filterScrollView.viewModel
        function onOfflineMapLocationsReceived(locations) {
            districtMap.appendSchoolLocations(locations);
        }
        function onOfflineMapLocationsCleared() {
            filterScrollView.selectedOfflineSchoolDetails = ({});
            districtMap.clearSchoolLocations();
        }
        function onOfflineMapDetailsChanged(schoolIds) {
            var schoolId = filterScrollView.selectedOfflineSchoolDetails.schoolId;
            if (schoolId !== undefined && schoolIds.indexOf(schoolId) >= 0)
                filterScrollView.selectedOfflineSchoolDetails = viewModel.offlineSchoolDetails(schoolId);
        }
    }
}
