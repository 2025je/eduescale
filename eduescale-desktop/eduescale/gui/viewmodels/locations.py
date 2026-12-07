import logging

from PySide6.QtCore import QObject, Signal, Slot

from eduescale.gui.contracts.ports import (
    DataSource,
    DistrictMapCatalogPort,
    LocationServicePort,
)

LOGGER = logging.getLogger(__name__)

LOCATION_PLACEHOLDERS = {
    "regions": "Todos los departamentos",
    "provinces": "Todas las provincias",
    "districts": "Todos los distritos",
}


class LocationSelectionViewModel(QObject):
    regionsChanged = Signal()
    provincesChanged = Signal()
    districtsChanged = Signal()
    stateChanged = Signal()
    statusChanged = Signal(str)

    def __init__(
        self,
        service: LocationServicePort,
        catalog: DistrictMapCatalogPort,
        data_source: DataSource,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._service = service
        self._catalog = catalog
        self._data_source = data_source
        self.regions = [{"label": "Cargando departamentos...", "code": ""}]
        self.provinces = [{"label": LOCATION_PLACEHOLDERS["provinces"], "code": ""}]
        self.districts = [{"label": LOCATION_PLACEHOLDERS["districts"], "code": ""}]
        self.regions_enabled = False
        self.provinces_enabled = False
        self.districts_enabled = False
        self._selected_region_code = ""
        self._selected_province_code = ""
        service.loaded.connect(self._locations_loaded)
        service.failed.connect(self._locations_failed)

    def reload(self, data_source: DataSource) -> None:
        self._data_source = data_source
        self._request_locations("regions")
        if self._selected_region_code:
            self._request_locations("provinces", self._selected_region_code)
        if self._selected_province_code:
            self._request_locations("districts", self._selected_province_code)

    @staticmethod
    def _location_options(placeholder: str, locations):
        return [{"label": placeholder, "code": ""}] + [
            {"label": name, "code": code} for code, name in locations
        ]

    def select_region(self, region_code: str) -> None:
        LOGGER.info("Selected department code %s.", region_code or "(all)")
        self._selected_region_code = region_code
        self._selected_province_code = ""
        self.provinces = self._location_options(
            "Cargando provincias..."
            if region_code
            else LOCATION_PLACEHOLDERS["provinces"],
            [],
        )
        self.districts = self._location_options(LOCATION_PLACEHOLDERS["districts"], [])
        self.provinces_enabled = bool(region_code)
        self.districts_enabled = False
        self.provincesChanged.emit()
        self.districtsChanged.emit()
        self.stateChanged.emit()
        if region_code:
            self._request_locations("provinces", region_code)

    def select_province(self, province_code: str) -> None:
        LOGGER.info("Selected province code %s.", province_code or "(all)")
        self._selected_province_code = province_code
        self.districts = self._location_options(
            "Cargando distritos..."
            if province_code
            else LOCATION_PLACEHOLDERS["districts"],
            [],
        )
        self.districts_enabled = bool(province_code)
        self.districtsChanged.emit()
        self.stateChanged.emit()
        if province_code:
            self._request_locations("districts", province_code)

    def _request_locations(self, kind: str, parent_code: str = "") -> None:
        if self._data_source == "online":
            self._service.load(kind, parent_code)
            return

        if kind == "regions":
            locations = [
                (code, department["name"])
                for code, department in self._catalog.map_department_metadata.items()
            ]
        elif kind == "provinces":
            locations = [
                (code, province["name"])
                for code, province in self._catalog.map_province_metadata.items()
                if province["departmentCode"] == parent_code
            ]
        elif kind == "districts":
            locations = [
                (code, district["district"])
                for code, district in self._catalog.district_metadata.items()
                if district["provinceCode"] == parent_code
            ]
        else:
            raise ValueError(f"Tipo de ubicación desconocido: {kind}")
        self._apply_locations(kind, parent_code, locations, "localmente")

    @Slot(str, str, object)
    def _locations_loaded(self, kind, parent_code, locations):
        if self._data_source != "online":
            return
        LOGGER.info(
            "Loaded %d %s for parent code %s.",
            len(locations),
            kind,
            parent_code or "(none)",
        )
        self._apply_locations(kind, parent_code, locations, "desde ESCALE")

    def _apply_locations(self, kind, parent_code, locations, source: str):
        if kind == "regions" and not parent_code:
            self.regions = self._location_options(
                LOCATION_PLACEHOLDERS["regions"], locations
            )
            self.regions_enabled = True
            self.regionsChanged.emit()
        elif kind == "provinces" and parent_code == self._selected_region_code:
            self.provinces = self._location_options(
                LOCATION_PLACEHOLDERS["provinces"], locations
            )
            self.provincesChanged.emit()
        elif kind == "districts" and parent_code == self._selected_province_code:
            self.districts = self._location_options(
                LOCATION_PLACEHOLDERS["districts"], locations
            )
            self.districtsChanged.emit()
        else:
            return

        self.statusChanged.emit(f"Ubicaciones cargadas {source}.")
        self.stateChanged.emit()

    @Slot(str, str, str)
    def _locations_failed(self, kind, parent_code, message):
        if self._data_source != "online":
            return
        LOGGER.error(
            "Failed to load %s for parent code %s: %s",
            kind,
            parent_code or "(none)",
            message,
        )
        if kind == "regions" and not parent_code:
            self.regions = [{"label": "No se pudo cargar", "code": ""}]
            self.regions_enabled = False
            self.regionsChanged.emit()
        elif kind == "provinces" and parent_code == self._selected_region_code:
            self.provinces = [{"label": "No se pudo cargar", "code": ""}]
            self.provincesChanged.emit()
        elif kind == "districts" and parent_code == self._selected_province_code:
            self.districts = [{"label": "No se pudo cargar", "code": ""}]
            self.districtsChanged.emit()
        else:
            return

        self.statusChanged.emit(
            f"No se pudo cargar la ubicación desde ESCALE: {message}"
        )
        self.stateChanged.emit()
