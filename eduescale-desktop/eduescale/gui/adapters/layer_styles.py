import json
import logging

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from eduescale.domain.layer_styles import (
    DEFAULT_LAYER_STYLES,
    VISIT_STATUSES,
    route_geojson,
    sanitize_layer_styles,
    sanitize_visits,
)
from eduescale.gui.services.preferences import DesktopPreferencesPort

LOGGER = logging.getLogger(__name__)


def _parse_shape(shape_json: str) -> list[list[float]] | None:
    try:
        shape = json.loads(shape_json) if shape_json else None
    except ValueError:
        return None
    if not isinstance(shape, list) or not all(
        isinstance(point, list)
        and len(point) == 2
        and all(isinstance(value, (int, float)) for value in point)
        for point in shape
    ):
        return None
    return shape


class LayerStylesController(QObject):
    stylesChanged = Signal()
    visitsChanged = Signal()

    def __init__(
        self, preferences: DesktopPreferencesPort, parent: QObject | None = None
    ):
        super().__init__(parent)
        self._preferences = preferences
        self._styles = sanitize_layer_styles(self._load("layerStyles"))
        self._visits = sanitize_visits(self._load("schoolVisits").get("statuses"))
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(300)
        self._save_timer.timeout.connect(self.save)

    def _load(self, section: str) -> dict:
        try:
            data = json.loads(self._preferences.ui_state(section))
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    @Property("QVariantMap", notify=stylesChanged)  # type: ignore[arg-type]
    def styles(self) -> dict:
        return self._styles

    @Property("QVariantMap", notify=visitsChanged)  # type: ignore[arg-type]
    def visits(self) -> dict:
        return self._visits

    @Slot(str, str, "QVariant")
    def setStyle(self, group: str, key: str, value) -> None:
        if group not in self._styles or key not in self._styles[group]:
            return
        candidate = {name: dict(values) for name, values in self._styles.items()}
        candidate[group][key] = value
        self._styles = sanitize_layer_styles(candidate)
        self.stylesChanged.emit()
        self._save_timer.start()

    @Slot()
    def resetStyles(self) -> None:
        self._styles = sanitize_layer_styles(DEFAULT_LAYER_STYLES)
        self.stylesChanged.emit()
        self._save_timer.start()

    @Slot(str, str)
    def setVisit(self, school_id: str, status: str) -> None:
        if not school_id or (status and status not in VISIT_STATUSES):
            return
        visits = dict(self._visits)
        if status:
            visits[school_id] = status
        else:
            visits.pop(school_id, None)
        self._visits = sanitize_visits(visits)
        self.visitsChanged.emit()
        self._save_timer.start()

    @Slot(float, float, float, float, float, float, str, result=str)
    def routeGeoJson(
        self,
        origin_lon: float,
        origin_lat: float,
        destination_lon: float,
        destination_lat: float,
        distance_km: float,
        seconds: float,
        shape_json: str = "",
    ) -> str:
        route = route_geojson(
            (origin_lon, origin_lat),
            (destination_lon, destination_lat),
            distance_km,
            seconds,
            _parse_shape(shape_json),
        )
        return json.dumps(route)

    @Slot()
    def save(self) -> None:
        saved = self._preferences.save_ui_state(
            "layerStyles", json.dumps(self._styles)
        ) and self._preferences.save_ui_state(
            "schoolVisits", json.dumps({"statuses": self._visits})
        )
        if not saved:
            LOGGER.error("No se pudo guardar el estilo de las capas.")
