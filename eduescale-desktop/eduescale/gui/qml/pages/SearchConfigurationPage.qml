pragma ComponentBehavior: Bound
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
    property bool stateReady: false
    property string pendingRegion: ""
    property string pendingProvince: ""
    property string pendingDistrict: ""
    signal selectOfflineDatabaseRequested
    signal saveOfflineDatabaseRequested

    function scheduleStateSave() {
        if (stateReady)
            searchStateTimer.restart()
    }

    function saveState() {
        if (!stateReady)
            return
        districtMap.saveState()
        var searches = []
        for (let index = 0; index < filterSetsModel.count; index++) {
            let item = filterSetsModel.get(index)
            searches.push({
                name: item.name, regionCode: item.regionCode,
                provinceCode: item.provinceCode, districtCode: item.districtCode,
                regionLabel: item.regionLabel, provinceLabel: item.provinceLabel,
                districtLabel: item.districtLabel, management: item.management,
                level: item.level
            })
        }
        viewModel.saveUiState("search", JSON.stringify({
            searches: searches,
            tab: locationTabs.currentIndex,
            districts: codeList(selectedDistrictCodes),
            region: pendingRegion || String(departmentCombo.currentValue || ""),
            province: pendingProvince || String(provinceCombo.currentValue || ""),
            district: pendingDistrict || String(districtCombo.currentValue || ""),
            management: selectedManagement(),
            levels: selectedLevels()
        }))
    }

    function restoreLocations() {
        if (pendingRegion) {
            let regionIndex = departmentCombo.indexOfValue(pendingRegion)
            if (regionIndex < 0)
                return
            let region = pendingRegion
            pendingRegion = ""
            departmentCombo.currentIndex = regionIndex
            viewModel.selectRegion(region)
        }
        if (pendingProvince) {
            let provinceIndex = provinceCombo.indexOfValue(pendingProvince)
            if (provinceIndex < 0)
                return
            let province = pendingProvince
            pendingProvince = ""
            provinceCombo.currentIndex = provinceIndex
            viewModel.selectProvince(province)
        }
        if (pendingDistrict) {
            let districtIndex = districtCombo.indexOfValue(pendingDistrict)
            if (districtIndex < 0)
                return
            districtCombo.currentIndex = districtIndex
            pendingDistrict = ""
        }
    }

    Component.onCompleted: {
        var state = JSON.parse(viewModel.loadUiState("search"))
        var management = typeof state.management === "string" ? state.management.split(",") : []
        var levels = typeof state.levels === "string" ? state.levels.split(",") : []
        publicManagement.checked = management.indexOf("publica_directa") >= 0
        publicConventionManagement.checked = management.indexOf("publica_convenio") >= 0
        privateManagement.checked = management.indexOf("privada") >= 0
        initialLevel.checked = levels.indexOf("inicial") >= 0
        primaryLevel.checked = levels.indexOf("primaria") >= 0
        secondaryLevel.checked = levels.indexOf("secundaria") >= 0
        alternativeLevel.checked = levels.indexOf("basica_alternativa") >= 0
        specialLevel.checked = levels.indexOf("educacion_especial") >= 0
        pedagogicalLevel.checked = levels.indexOf("superior_pedagogica") >= 0
        artisticLevel.checked = levels.indexOf("superior_artistica") >= 0
        technologicalLevel.checked = levels.indexOf("superior_tecnologica") >= 0
        cetproLevel.checked = levels.indexOf("cetpro") >= 0
        if (Array.isArray(state.searches))
            for (let i = 0; i < state.searches.length; i++)
                filterSetsModel.append(state.searches[i])
        if (Array.isArray(state.districts)) {
            let knownDistricts = state.districts.filter(
                code => Boolean(viewModel.mapDistrictProperties(String(code)))
            )
            if (knownDistricts.length !== state.districts.length)
                console.warn("Se omitieron distritos guardados que ya no existen.")
            mapSelection.update("district", knownDistricts)
        }
        if (state.tab === 1)
            locationTabs.currentIndex = 1
        pendingRegion = typeof state.region === "string" ? state.region : ""
        pendingProvince = typeof state.province === "string" ? state.province : ""
        pendingDistrict = typeof state.district === "string" ? state.district : ""
        restoreLocations()
        stateReady = true
    }
    Timer {
        id: searchStateTimer
        interval: 300
        onTriggered: filterScrollView.saveState()
    }
    Connections {
        target: filterScrollView.viewModel
        function onRegionsChanged() { Qt.callLater(filterScrollView.restoreLocations) }
        function onProvincesChanged() { Qt.callLater(filterScrollView.restoreLocations) }
        function onDistrictsChanged() { Qt.callLater(filterScrollView.restoreLocations) }
    }
    Connections {
        target: filterSetsModel
        function onCountChanged() { filterScrollView.scheduleStateSave() }
        function onDataChanged() { filterScrollView.scheduleStateSave() }
    }
    Connections {
        target: mapSelection
        function onDistrictCodesChanged() { filterScrollView.scheduleStateSave() }
    }

    ListModel {
        id: filterSetsModel
        objectName: "filterSetsModel"
    }

    MapSelectionState {
        id: mapSelection
    }

    function codeList(values) {
        if (!Array.isArray(values))
            return [];
        var result = [];
        for (let index = 0; index < values.length; index++) {
            if (values[index] !== undefined && values[index] !== null)
                result.push(String(values[index]));
        }
        return result;
    }

    function selectedComboCodes(combo) {
        if (!combo || combo.currentValue === undefined
                || combo.currentValue === null || combo.currentValue === "")
            return [];
        return [String(combo.currentValue)];
    }

    function effectiveDistrictCodes() {
        if (!viewModel || typeof viewModel.effectiveDistrictCodes !== "function")
            return [];
        if (locationTabs && locationTabs.currentIndex === 1) {
            return viewModel.effectiveDistrictCodes(
                selectedComboCodes(departmentCombo),
                selectedComboCodes(provinceCombo),
                selectedComboCodes(districtCombo)
            );
        }
        return viewModel.effectiveDistrictCodes(
            codeList(selectedDepartmentCodes),
            codeList(selectedProvinceCodes),
            codeList(selectedDistrictCodes)
        );
    }

    function updateMapSelection(level, codes) {
        if (!mapSelection.update(level, codes)) {
            filterNotice = "El mapa solo permite seleccionar distritos.";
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
        for (let index = 0; index < codes.length; index++) {
            let code = String(codes[index]);
            let properties = viewModel.mapDistrictProperties(code);
            if (!properties) {
                filterNotice = "No se encontró la información de uno de los distritos sugeridos.";
                return false;
            }
            if (uniqueCodes.indexOf(code) < 0) {
                uniqueCodes.push(code);
            }
        }

        locationTabs.currentIndex = 0;
        clearLocationSelection();
        if (!mapSelection.update("district", uniqueCodes)) {
            clearMapSelection();
            filterNotice = "No se pudo aplicar la selección de distritos sugeridos.";
            return false;
        }
        filterNotice = uniqueCodes.length + " distritos seleccionados. Pulsa «Agregar búsqueda» para usarlos como filtro.";
        return true;
    }

    function clearCriteriaSelection() {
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

    function clearSavedSearches() {
        filterSetsModel.clear();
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
        for (let codeIndex = 0; codeIndex < selectedCodes.length; codeIndex++) {
            let districtCode = selectedCodes[codeIndex];
            let properties = districtCode ? viewModel.mapDistrictProperties(districtCode) : null;
            if (districtCode && !properties) {
                filterNotice = "No se encontró la información de uno de los distritos seleccionados.";
                return;
            }
            let filterSet = {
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
            let key = viewModel.savedSearchKey(filterSet);
            let alreadyAdded = false;
            for (let index = 0; index < filterSetsModel.count; index++) {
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
        for (let index = 0; index < filterSetsModel.count; index++) {
            let filterSet = filterSetsModel.get(index);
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
        for (let index = 0; index < filterSetsModel.count; index++) {
            let search = filterSetsModel.get(index);
            let location = [];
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
    Layout.preferredHeight: Math.max(
        160,
        window.contentItem.height - headerHeight - stepHeaderHeight
            - stepHeaderBottomMargin - 20 - actionBarHeight - 8
    )
    padding: 8
    clip: true
    contentWidth: availableWidth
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
        spacing: 10

        Label {
            objectName: "filtersStepTitle"
            Layout.fillWidth: true
            text: "Paso 3 de 4 · Filtros"
            color: filterScrollView.window.textColor
            font.pixelSize: filterScrollView.window.sectionTitleFontSize
            font.weight: Font.DemiBold
        }

        GridLayout {
            id: searchWorkspace
            objectName: "searchWorkspace"
            Layout.fillWidth: true
            columns: filterScrollView.window.width < 1100 ? 1 : 2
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
                    radius: filterScrollView.window.cardRadius
                    color: filterScrollView.window.surfaceColor
                    border.width: 1
                    border.color: filterScrollView.window.borderColor
                }

                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8

                    Label {
                        text: "Ubicación y criterios"
                        color: filterScrollView.window.textColor
                        font.pixelSize: filterScrollView.window.sectionTitleFontSize
                        font.weight: Font.DemiBold
                    }

                    GridLayout {
                        id: filterGrid
                        objectName: "filterGrid"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.alignment: Qt.AlignTop
                        columns: filterScrollView.window.width < 720 ? 1 : 2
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
                                onCurrentIndexChanged: filterScrollView.scheduleStateSave()
                                objectName: "locationTabs"
                                Layout.fillWidth: true
                                enabled: !filterScrollView.viewModel.operationRunning
                                padding: 4
                                spacing: 2
                                background: Rectangle {
                                    radius: filterScrollView.window.controlRadius
                                    color: EduStyle.Style.tabTrackColor
                                    border.width: 1
                                    border.color: filterScrollView.window.borderColor
                                }

                                StyledTabButton {
                                    id: mapLocationTabButton
                                    objectName: "mapLocationTab"
                                    labelObjectName: "mapLocationTabLabel"
                                    indicatorObjectName: "mapLocationTabIndicator"
                                    text: "Distritos sugeridos"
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
                                            color: filterScrollView.window.textColor
                                            font.weight: Font.DemiBold
                                            text: "Distritos seleccionados"
                                        }
                                    }

                                    DistrictMap {
                                        id: districtMap
                                        stateStore: filterScrollView.viewModel
                                        objectName: "districtMap"
                                        visible: false
                                        schoolOverlayControl: filterScrollView.viewModel.dataSource === "offline"
                                        schoolOverlay: filterScrollView.viewModel.dataSource === "offline" && districtMap.schoolLocationsVisible
                                        travelEnabled: true
                                        autoSuggestTravelDistricts: false
                                        travelController: filterScrollView.viewModel.travelTimes.offline
                                        basemapController: filterScrollView.viewModel.basemap
                                        selectedSchoolForTravel: filterScrollView.selectedOfflineSchoolDetails.schoolId !== undefined ? filterScrollView.selectedOfflineSchoolDetails : null
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        Layout.minimumHeight: 250
                                        Layout.preferredHeight: 300
                                        enabled: !filterScrollView.viewModel.operationRunning
                                        mapLevel: filterScrollView.mapLevel
                                        parentCodes: []
                                        selectionCodes: filterScrollView.selectedDistrictCodes
                                        departmentMetadata: filterScrollView.viewModel.mapDepartmentMetadata
                                        provinceMetadata: filterScrollView.viewModel.mapProvinceMetadata
                                        districtCodes: filterScrollView.viewModel.districtCodes
                                        suggestionsAlert: filterScrollView.window.travelSuggestionsAlert
                                        suggestionsCount: filterScrollView.window.travelDistrictSuggestionModel.count
                                        onSuggestionsRequested: filterScrollView.window.openTravelDistrictSuggestions()
                                        onSelectedCodesChanged: filterScrollView.filterNotice = ""
                                        onDistrictsSuggested: function (
                                            suggestions, parameters, controller
                                        ) {
                                            filterScrollView.window.showTravelDistrictSuggestions(
                                                suggestions, parameters, controller
                                            );
                                        }
                                        onMapSelectionChanged: function (level, codes) {
                                            filterScrollView.updateMapSelection(level, codes);
                                        }
                                        onSchoolSelected: function (schoolId) {
                                            var details = filterScrollView.viewModel.offlineSchoolDetails(schoolId);
                                            if (details.schoolId)
                                                filterScrollView.selectedOfflineSchoolDetails = details;
                                        }
                                        onOfflineSchoolVisibilityChanged: function (visible) {
                                            filterScrollView.viewModel.setOfflineMapVisible(districtMap.visible && visible);
                                        }
                                        onOfflineSchoolViewportChanged: function (west, south, east, north) {
                                            if (districtMap.visible)
                                                filterScrollView.viewModel.setOfflineMapViewport(west, south, east, north);
                                        }
                                        onVisibleChanged: filterScrollView.viewModel.setOfflineMapVisible(
                                            visible && districtMap.schoolLocationsVisible)
                                        Component.onCompleted: Qt.callLater(function () {
                                            filterScrollView.viewModel.setOfflineMapVisible(
                                                districtMap.visible && districtMap.schoolLocationsVisible);
                                        })
                                    }

                                    ListView {
                                        objectName: "selectedDistrictList"
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        clip: true
                                        model: filterScrollView.selectedDistrictCodes
                                        delegate: RowLayout {
                                            id: selectedDistrictDelegate
                                            objectName: "selectedDistrictDelegate"
                                            required property string modelData
                                            width: ListView.view.width
                                                - (selectedDistrictScrollBar.visible
                                                   ? selectedDistrictScrollBar.width + 4 : 0)

                                            Label {
                                                Layout.fillWidth: true
                                                wrapMode: Text.WordWrap
                                                text: {
                                                    let info = filterScrollView.viewModel.mapDistrictProperties(selectedDistrictDelegate.modelData)
                                                    return info ? [info.district, info.province, info.department].filter(Boolean).join(" · ")
                                                        : selectedDistrictDelegate.modelData
                                                }
                                            }
                                            StyledButton {
                                                objectName: "removeSuggestedDistrictButton"
                                                text: "Quitar"
                                                Accessible.name: "Quitar distrito " + selectedDistrictDelegate.modelData
                                                onClicked: {
                                                    let codes = filterScrollView.selectedDistrictCodes.slice()
                                                    codes.splice(codes.indexOf(selectedDistrictDelegate.modelData), 1)
                                                    filterScrollView.updateMapSelection("district", codes)
                                                }
                                            }
                                        }
                                        ScrollBar.vertical: StyledScrollBar {
                                            id: selectedDistrictScrollBar
                                            objectName: "selectedDistrictScrollBar"
                                            policy: ScrollBar.AsNeeded
                                        }
                                    }

                                    Label {
                                        Layout.fillWidth: true
                                        visible: filterScrollView.selectedDistrictCodes.length === 0
                                        text: "No hay distritos seleccionados. Vuelve a sugerencias o elige una ubicación."
                                        wrapMode: Text.WordWrap
                                        color: filterScrollView.window.mutedTextColor
                                    }

                                    Loader {
                                        id: offlineDetailsLoader
                                        property var ownerWindow: filterScrollView.window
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
                                        model: filterScrollView.viewModel.regions
                                        textRole: "label"
                                        valueRole: "code"
                                        enabled: filterScrollView.viewModel.regionsEnabled && !filterScrollView.viewModel.operationRunning
                                        onActivated: function (index) {
                                            filterScrollView.pendingRegion = ""
                                            filterScrollView.pendingProvince = ""
                                            filterScrollView.pendingDistrict = ""
                                            filterScrollView.viewModel.selectRegion(currentValue);
                                            provinceCombo.currentIndex = 0;
                                            districtCombo.currentIndex = 0;
                                            filterScrollView.filterNotice = "";
                                            filterScrollView.scheduleStateSave()
                                        }
                                    }
                                    StyledComboBox {
                                        id: provinceCombo
                                        objectName: "provinceCombo"
                                        Layout.fillWidth: true
                                        model: filterScrollView.viewModel.provinces
                                        textRole: "label"
                                        valueRole: "code"
                                        enabled: filterScrollView.viewModel.provincesEnabled && !filterScrollView.viewModel.operationRunning
                                        onActivated: function (index) {
                                            filterScrollView.pendingProvince = ""
                                            filterScrollView.pendingDistrict = ""
                                            filterScrollView.viewModel.selectProvince(currentValue);
                                            districtCombo.currentIndex = 0;
                                            filterScrollView.filterNotice = "";
                                            filterScrollView.scheduleStateSave()
                                        }
                                    }
                                    StyledComboBox {
                                        id: districtCombo
                                        objectName: "districtCombo"
                                        Layout.fillWidth: true
                                        model: filterScrollView.viewModel.districts
                                        textRole: "label"
                                        valueRole: "code"
                                        enabled: filterScrollView.viewModel.districtsEnabled && !filterScrollView.viewModel.operationRunning
                                        onActivated: {
                                            filterScrollView.pendingDistrict = ""
                                            filterScrollView.filterNotice = ""
                                            filterScrollView.scheduleStateSave()
                                        }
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
                                color: filterScrollView.window.mutedTextColor
                                wrapMode: Text.WordWrap
                                text: {
                                    var count = filterScrollView.effectiveDistrictCodes().length;
                                    return count ? count + " distritos" : "Todo el Perú";
                                }
                            }

                            Label {
                                text: "Gestión"
                                color: filterScrollView.window.mutedTextColor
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
                                    enabled: !filterScrollView.viewModel.operationRunning
                                    onToggled: { filterScrollView.filterNotice = ""; filterScrollView.scheduleStateSave() }
                                }
                                StyledCheckBox {
                                    id: publicConventionManagement
                                    objectName: "publicConventionManagement"
                                    text: "Parroquial"
                                    enabled: !filterScrollView.viewModel.operationRunning
                                    onToggled: { filterScrollView.filterNotice = ""; filterScrollView.scheduleStateSave() }
                                }
                                StyledCheckBox {
                                    id: privateManagement
                                    objectName: "privateManagement"
                                    text: "Privada"
                                    enabled: !filterScrollView.viewModel.operationRunning
                                    onToggled: { filterScrollView.filterNotice = ""; filterScrollView.scheduleStateSave() }
                                }
                            }

                            Label {
                                text: "Nivel educativo"
                                color: filterScrollView.window.mutedTextColor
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
                                    enabled: !filterScrollView.viewModel.operationRunning
                                    onToggled: { filterScrollView.filterNotice = ""; filterScrollView.scheduleStateSave() }
                                }
                                StyledCheckBox {
                                    id: primaryLevel
                                    objectName: "primaryLevel"
                                    text: "Primaria"
                                    enabled: !filterScrollView.viewModel.operationRunning
                                    onToggled: { filterScrollView.filterNotice = ""; filterScrollView.scheduleStateSave() }
                                }
                                StyledCheckBox {
                                    id: secondaryLevel
                                    objectName: "secondaryLevel"
                                    text: "Secundaria"
                                    enabled: !filterScrollView.viewModel.operationRunning
                                    onToggled: { filterScrollView.filterNotice = ""; filterScrollView.scheduleStateSave() }
                                }
                                StyledCheckBox {
                                    id: alternativeLevel
                                    objectName: "alternativeLevel"
                                    text: "Básica Alternativa"
                                    enabled: !filterScrollView.viewModel.operationRunning
                                    onToggled: { filterScrollView.filterNotice = ""; filterScrollView.scheduleStateSave() }
                                }
                                StyledCheckBox {
                                    id: specialLevel
                                    objectName: "specialLevel"
                                    text: "Educación Especial"
                                    enabled: !filterScrollView.viewModel.operationRunning
                                    onToggled: { filterScrollView.filterNotice = ""; filterScrollView.scheduleStateSave() }
                                }
                                StyledCheckBox {
                                    id: pedagogicalLevel
                                    objectName: "pedagogicalLevel"
                                    text: "Superior Pedagógica"
                                    enabled: !filterScrollView.viewModel.operationRunning
                                    onToggled: { filterScrollView.filterNotice = ""; filterScrollView.scheduleStateSave() }
                                }
                                StyledCheckBox {
                                    id: artisticLevel
                                    objectName: "artisticLevel"
                                    text: "Superior Artística"
                                    enabled: !filterScrollView.viewModel.operationRunning
                                    onToggled: { filterScrollView.filterNotice = ""; filterScrollView.scheduleStateSave() }
                                }
                                StyledCheckBox {
                                    id: technologicalLevel
                                    objectName: "technologicalLevel"
                                    text: "Superior Tecnológica"
                                    enabled: !filterScrollView.viewModel.operationRunning
                                    onToggled: { filterScrollView.filterNotice = ""; filterScrollView.scheduleStateSave() }
                                }
                                StyledCheckBox {
                                    id: cetproLevel
                                    objectName: "cetproLevel"
                                    text: "CETPRO"
                                    enabled: !filterScrollView.viewModel.operationRunning
                                    onToggled: { filterScrollView.filterNotice = ""; filterScrollView.scheduleStateSave() }
                                }
                            }

                            Label {
                                Layout.fillWidth: true
                                Layout.maximumWidth: filterGrid.columns === 2 ? 260 : 16777215
                                text: "Límites INEI 2023; Alto Trujillo y Santa Rosa de Loreto son aproximados."
                                color: filterScrollView.window.mutedTextColor
                                wrapMode: Text.WordWrap
                                font.pixelSize: filterScrollView.window.captionFontSize
                            }

                            Label {
                                objectName: "searchHelpText"
                                Layout.fillWidth: true
                                Layout.maximumWidth: filterGrid.columns === 2 ? 260 : 16777215
                                text: filterScrollView.filterNotice.length ? filterScrollView.filterNotice : "Selecciona ubicación, gestión y nivel educativo."
                                color: filterScrollView.window.mutedTextColor
                                wrapMode: Text.WordWrap
                                font.pixelSize: filterScrollView.window.smallFontSize
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                Layout.maximumWidth: filterGrid.columns === 2 ? 260 : 16777215
                                spacing: 8

                                StyledButton {
                                    id: addFilterSetButton
                                    objectName: "addFilterSetButton"
                                    labelObjectName: "addFilterSetButtonLabel"
                                    variant: "primary"
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    implicitHeight: filterScrollView.window.actionButtonHeight
                                    font.pixelSize: filterScrollView.window.bodyFontSize
                                    padding: 8
                                    text: "Agregar búsqueda"
                                    enabled: !filterScrollView.viewModel.operationRunning && filterScrollView.selectedManagement().length > 0 && filterScrollView.selectedLevels().length > 0
                                    onClicked: filterScrollView.addFilterSet()
                                }

                                StyledButton {
                                    objectName: "clearCriteriaSelectionButton"
                                    variant: "secondary"
                                    Layout.preferredWidth: 120
                                    Layout.minimumWidth: 110
                                    Layout.maximumWidth: 128
                                    implicitHeight: filterScrollView.window.actionButtonHeight
                                    font.pixelSize: filterScrollView.window.captionFontSize
                                    padding: 4
                                    text: "Limpiar selección"
                                    Accessible.name: "Limpiar selección de tipo de colegio y nivel educativo"
                                    ToolTip.visible: hovered
                                    ToolTip.text: Accessible.name
                                    enabled: !filterScrollView.viewModel.operationRunning
                                        && (filterScrollView.selectedManagement().length > 0
                                            || filterScrollView.selectedLevels().length > 0)
                                    onClicked: filterScrollView.clearCriteriaSelection()
                                }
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

                DataSourcePanel {
                    Layout.fillWidth: true
                    viewModel: filterScrollView.viewModel
                    windowWidth: filterScrollView.window.width
                    workflowStep: filterScrollView.window.workflowStep
                    onSelectOfflineDatabaseRequested: filterScrollView.selectOfflineDatabaseRequested()
                    onSaveOfflineDatabaseRequested: filterScrollView.saveOfflineDatabaseRequested()
                }

                SavedSearchesPanel {
                    id: searchesCard
                    Layout.fillWidth: true
                    viewModel: filterScrollView.window.viewModel
                    searchModel: filterSetsModel
                    windowWidth: filterScrollView.window.width
                    windowHeight: filterScrollView.window.height
                    operationRunning: filterScrollView.window.viewModel ? filterScrollView.window.viewModel.operationRunning : false
                    filterNotice: filterScrollView.filterNotice
                    onClearSavedSearchesRequested: filterScrollView.clearSavedSearches()
                }
            }
        }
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
        function onOfflineMapLocationsRemoved(schoolIds) {
            if (schoolIds.indexOf(filterScrollView.selectedOfflineSchoolDetails.schoolId) >= 0)
                filterScrollView.selectedOfflineSchoolDetails = ({});
            districtMap.removeSchoolLocations(schoolIds);
        }
        function onOfflineMapLimitChanged(exceeded) {
            districtMap.offlineSchoolLimitExceeded = exceeded;
            if (filterScrollView.viewModel.layerManager)
                filterScrollView.viewModel.layerManager.setSchoolsLimited(exceeded, filterScrollView.viewModel.schoolLimitMessage);
        }
        function onOfflineMapDetailsChanged(schoolIds) {
            var schoolId = filterScrollView.selectedOfflineSchoolDetails.schoolId;
            if (schoolId !== undefined && schoolIds.indexOf(schoolId) >= 0)
                filterScrollView.selectedOfflineSchoolDetails = filterScrollView.viewModel.offlineSchoolDetails(schoolId);
        }
    }
}
