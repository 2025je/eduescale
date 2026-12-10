"""Adaptador de MapLibre para el administrador de capas.

El dominio no conoce MapLibre. Aquí se traducen sus eventos a órdenes
(``LayerOp``) que el mapa aplica con ``window.applyLayerOps``. Los datos de los
colegios, distritos, rutas y áreas siguen viajando por la API existente del
mapa, por lo que las operaciones de fuentes no mueven datos.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from eduescale.domain.layers import (
    DataSource,
    Layer,
    LayerError,
    LayerGroup,
    LayerManager,
    new_id,
)

LayerOp = dict[str, Any]
EmitOps = Callable[[list[LayerOp]], None]

_OPACITY_PROPERTY = {
    "marker": "circle-opacity",
    "label": "text-opacity",
    "line": "line-opacity",
    "outline": "line-opacity",
    "fill": "fill-opacity",
    "raster": "raster-opacity",
}
_GLYPH_FONT = ["Noto Sans Regular"]

# Capas integradas: renderer -> [(id de capa MapLibre, propiedad de opacidad)].
BUILTIN_LAYERS: dict[str, dict[str, Any]] = {
    "districts": {
        "name": "Distritos",
        "geometry": "polygon",
        "source": "districts",
        "renderers": {
            "outline": [("boundary-outline", "line-opacity")],
        },
    },
    "selectedDistricts": {
        "name": "Distritos seleccionados",
        "geometry": "polygon",
        "source": "districts",
        "renderers": {
            "fill": [("boundary-selected-fill", "fill-opacity")],
            "outline": [("boundary-selected-outline", "line-opacity")],
        },
    },
    "reach": {
        "name": "Áreas alcanzables",
        "geometry": "polygon",
        "source": "reach",
        "renderers": {
            "fill": [
                ("travel-area-fill", "fill-opacity"),
                ("travel-road-area-fill", "fill-opacity"),
            ],
            "outline": [
                ("travel-area-outline", "line-opacity"),
                ("travel-road-area-outline", "line-opacity"),
                ("travel-road-circle-outline", "line-opacity"),
                ("travel-road-radius-outline", "line-opacity"),
            ],
        },
    },
    "routes": {
        "name": "Rutas",
        "geometry": "line",
        "source": "routes",
        "renderers": {
            "line": [("route-line", "line-opacity")],
            "label": [("route-label", "text-opacity")],
        },
    },
    # Teselas vectoriales de la red vial descargada; no se piden si está oculta.
    "roads": {
        "name": "Carreteras",
        "geometry": "line",
        "source": "roads",
        "renderers": {
            "line": [
                ("road-major", "line-opacity"),
                ("road-secondary", "line-opacity"),
                ("road-minor", "line-opacity"),
            ],
        },
        "layout_visibility": True,
        "default_visible": False,
        "append": True,
    },
    "heatmap": {
        "name": "Mapa de calor de colegios",
        "geometry": "point",
        "source": "schools",
        "renderers": {"marker": [("school-heat", "heatmap-opacity")]},
        "layout_visibility": True,
        "default_visible": False,
        "append": True,
    },
    # Regla de medición dibujada con la herramienta de distancias.
    "measure": {
        "name": "Medición",
        "geometry": "line",
        "source": "measure",
        "renderers": {
            "line": [("measure-line", "line-opacity")],
            "marker": [("measure-points", "circle-opacity")],
        },
        "append": True,
    },
    "origin": {
        "name": "Origen (Plaza de Armas)",
        "geometry": "point",
        "source": "origin",
        "renderers": {
            "marker": [("travel-origin-point", "circle-opacity")],
            "label": [("travel-origin-label", "text-opacity")],
        },
    },
    "schools": {
        "name": "Colegios",
        "geometry": "point",
        "source": "schools",
        "renderers": {
            "marker": [
                ("school-points", "circle-opacity"),
                ("school-clusters", "circle-opacity"),
                ("school-level-icons", "text-opacity"),
            ],
            "label": [("school-labels", "text-opacity")],
        },
        "base_filters": {
            "school-points": ["!", ["has", "point_count"]],
            "school-level-icons": [
                "all",
                ["!", ["has", "point_count"]],
                ["!=", ["get", "nivelGlifos"], ""],
            ],
            "school-labels": ["!", ["has", "point_count"]],
        },
    },
    "visits": {
        "name": "Visitas",
        "geometry": "point",
        "source": "schools",
        "renderers": {"marker": [("school-visits", "icon-opacity")]},
    },
    # El estilo base lo gestiona MapLibre; la capa solo aloja su selector.
    "basemap": {
        "name": "Mapa base",
        "geometry": "raster",
        "source": "basemap",
        "renderers": {"raster": []},
    },
}

BUILTIN_SOURCES: dict[str, dict[str, Any]] = {
    "basemap": {
        "name": "Mapa base",
        "type": "eduescale",
        "format": "raster",
        "location": "eduescale://basemap",
        "maplibre": "basemap",
        "geometry": "raster",
    },
    "schools": {
        "name": "Colegios",
        "type": "eduescale",
        "format": "records",
        "location": "eduescale://schools",
        "maplibre": "schools-live",
        "geometry": "point",
    },
    "districts": {
        "name": "Distritos",
        "type": "local",
        "format": "vector-tiles",
        "location": "eduescale://districts",
        "maplibre": "boundaries",
        "geometry": "polygon",
    },
    "routes": {
        "name": "Rutas",
        "type": "eduescale",
        "format": "geojson",
        "location": "eduescale://routes",
        "maplibre": "school-route",
        "geometry": "line",
    },
    "origin": {
        "name": "Origen de viaje",
        "type": "eduescale",
        "format": "geojson",
        "location": "eduescale://origin",
        "maplibre": "travel-origin",
        "geometry": "point",
    },
    "roads": {
        "name": "Red vial",
        "type": "local",
        "format": "vector-tiles",
        "location": "eduescale://roads",
        "maplibre": "road-network",
        "geometry": "line",
    },
    "measure": {
        "name": "Medición",
        "type": "eduescale",
        "format": "geojson",
        "location": "eduescale://measure",
        "maplibre": "measure",
        "geometry": "line",
    },
    "reach": {
        "name": "Áreas de viaje",
        "type": "eduescale",
        "format": "geojson",
        "location": "eduescale://reach",
        "maplibre": "travel-area",
        "geometry": "polygon",
    },
}

# Fuentes GeoJSON de MapLibre sobre las que se pueden crear capas propias.
DERIVABLE_SOURCES = {"schools-live", "school-route", "travel-area", "travel-origin"}

# Campos que realmente llevan los elementos de cada fuente; "values" son los
# valores conocidos y "numeric" indica si se compara como número.
SOURCE_FIELDS: dict[str, list[dict[str, Any]]] = {
    "schools-live": [
        {
            "name": "gestionTipo",
            "label": "Tipo de gestión",
            "values": ["publica", "privada", "mixta", "desconocida"],
        },
        {"name": "nivelGlifos", "label": "Niveles (P, S…)", "values": []},
        {"name": "nombre", "label": "Nombre", "values": []},
        {
            "name": "visitStatus",
            "label": "Estado de visita",
            "values": ["visitado", "pendiente", "observaciones"],
        },
    ],
    "school-route": [{"name": "label", "label": "Etiqueta de la ruta", "values": []}],
    "travel-origin": [{"name": "label", "label": "Nombre del origen", "values": []}],
    "travel-area": [
        {
            "name": "travelBand",
            "label": "Franja de tiempo (1 = más cerca)",
            "numeric": True,
            "values": ["1", "2", "3", "4"],
        }
    ],
}

_DEFAULT_TREE = (
    ("Colegios y visitas", ("visits", "schools", "heatmap")),
    ("Viaje", ("origin", "routes", "roads", "measure")),
    ("Territorio", ("selectedDistricts", "districts", "reach")),
    ("Mapa", ("basemap",)),
)


def register_builtin_sources(manager: LayerManager) -> None:
    for source_id, spec in BUILTIN_SOURCES.items():
        manager.sources.register(
            DataSource(
                id=source_id,
                name=spec["name"],
                type=spec["type"],
                format=spec["format"],
                location=spec["location"],
                state="ready",
                metadata={"maplibre": spec["maplibre"], "geometry": spec["geometry"]},
            )
        )


def _create_builtin(
    manager: LayerManager, key: str, parent_id: str, index: int | None
) -> None:
    spec = BUILTIN_LAYERS[key]
    layer = manager.create_layer(
        spec["name"],
        spec["geometry"],
        [spec["source"]],
        parent_id=parent_id,
        index=index,
        renderers=list(spec["renderers"]),
        metadata={"builtin": key},
    )
    if not spec.get("default_visible", True):
        manager.set_visible(layer.id, False)


def seed_default_layers(manager: LayerManager) -> None:
    """Crea el árbol inicial con las capas que ya dibuja el mapa."""
    register_builtin_sources(manager)
    for group_name, keys in reversed(_DEFAULT_TREE):
        group = manager.create_group(group_name, index=0)
        for key in keys:
            _create_builtin(manager, key, group.id, None)


def add_missing_builtin_layers(manager: LayerManager) -> None:
    """Añade capas integradas nuevas a un árbol guardado con una versión anterior."""
    for layer in manager.layers():
        if is_builtin(layer):
            layer.renderers = list(
                BUILTIN_LAYERS[layer.metadata["builtin"]]["renderers"]
            )
    present = {layer.metadata.get("builtin") for layer in manager.layers()}
    for group_name, keys in _DEFAULT_TREE:
        group = next(
            (
                node
                for node in manager.walk()
                if isinstance(node, LayerGroup) and node.name == group_name
            ),
            None,
        )
        for key in keys:
            if key in present:
                continue
            _create_builtin(
                manager,
                key,
                group.id if group else "root",
                None if BUILTIN_LAYERS[key].get("append") else 0,
            )


def default_layout(data: dict[str, Any]) -> dict[str, Any]:
    """Devuelve ``data`` con grupos y capas integradas en su ubicación original.

    Los grupos y capas creados por el usuario se conservan: las capas propias que
    estaban dentro de un grupo integrado quedan tras las integradas y el resto
    de nodos propios sigue al final de la raíz.
    """
    default_names = {name for name, _ in _DEFAULT_TREE}
    tree: list[dict[str, Any]] = list(data.get("tree", []))
    groups: dict[str, dict[str, Any]] = {}

    def pull_groups(children: list[dict[str, Any]]) -> None:
        for child in list(children):
            if child.get("kind") != "group":
                continue
            if child.get("name") in default_names and child["name"] not in groups:
                children.remove(child)
                groups[child["name"]] = child
                pull_groups(child["children"])
            else:
                pull_groups(child["children"])

    builtins: dict[str, dict[str, Any]] = {}

    def pull_builtins(children: list[dict[str, Any]]) -> None:
        for child in list(children):
            if child.get("kind") == "group":
                pull_builtins(child["children"])
                continue
            key = child.get("metadata", {}).get("builtin")
            if key in BUILTIN_LAYERS and key not in builtins:
                children.remove(child)
                builtins[key] = child

    pull_groups(tree)
    pull_builtins(tree)
    for group in groups.values():
        pull_builtins(group["children"])

    ordered: list[dict[str, Any]] = []
    for name, keys in _DEFAULT_TREE:
        group = groups.get(name) or {
            "kind": "group",
            "id": new_id("group"),
            "name": name,
            "visible": True,
            "expanded": True,
            "children": [],
        }
        group["children"] = [builtins[k] for k in keys if k in builtins] + group[
            "children"
        ]
        ordered.append(group)
    return {**data, "tree": ordered + tree}


def is_builtin(layer: Layer) -> bool:
    return layer.metadata.get("builtin") in BUILTIN_LAYERS


def filter_expression(
    filters: list[dict[str, Any]], base: list[Any] | None = None
) -> list[Any] | None:
    conditions: list[Any] = [base] if base else []
    conditions += [[f["op"], ["get", f["property"]], f["value"]] for f in filters]
    if not conditions:
        return None
    return conditions[0] if len(conditions) == 1 else ["all", *conditions]


class MapLibreEngine:
    """Implementa ``MapEnginePort`` para el mapa MapLibre de EduEscale."""

    def __init__(self, manager: LayerManager, emit: EmitOps) -> None:
        self._manager = manager
        self._emit = emit
        self._visible: dict[str, bool] = {}
        self._opacity: dict[str, float] = {}

    # Los datos los administra el repositorio de EduEscale a través del mapa.
    def add_source(self, source: DataSource) -> None:
        return None

    def update_source(self, source: DataSource) -> None:
        return None

    def remove_source(self, source_id: str) -> None:
        return None

    def add_layer(self, layer: Layer, renderer: str, before: str | None) -> None:
        self._visible[layer.id] = layer.visible
        self._opacity[layer.id] = layer.opacity
        if is_builtin(layer):
            return
        self._emit([{"op": "add", "spec": self._derived_spec(layer, renderer)}])

    def remove_layer(self, layer_id: str, renderer: str) -> None:
        self._visible.pop(layer_id, None)
        self._opacity.pop(layer_id, None)
        self._emit([{"op": "remove", "id": f"{layer_id}-{renderer}"}])

    def set_visibility(self, layer_id: str, renderer: str, visible: bool) -> None:
        self._visible[layer_id] = visible
        layer = self._manager.layer(layer_id)
        if is_builtin(layer):
            spec = BUILTIN_LAYERS[layer.metadata["builtin"]]
            if spec.get("layout_visibility"):
                # Oculta de verdad para que el mapa no pida teselas que no se ven.
                self._emit(
                    [
                        {
                            "op": "layout",
                            "id": map_id,
                            "property": "visibility",
                            "value": "visible" if visible else "none",
                        }
                        for map_id, _ in spec["renderers"].get(renderer, [])
                    ]
                )
                return
            # La visibilidad de estas capas la gobiernan los modos del mapa;
            # se oculta con opacidad para no pelear con ellos.
            self._emit(self._opacity_ops(layer, renderer))
        else:
            self._emit(
                [
                    {
                        "op": "layout",
                        "id": f"{layer_id}-{renderer}",
                        "property": "visibility",
                        "value": "visible" if visible else "none",
                    }
                ]
            )

    def set_opacity(self, layer_id: str, renderer: str, opacity: float) -> None:
        self._opacity[layer_id] = opacity
        self._emit(self._opacity_ops(self._manager.layer(layer_id), renderer))

    def set_style(self, layer: Layer, renderer: str) -> None:
        if is_builtin(layer):
            return  # Sus estilos los gestiona LayerStylesController.
        self._emit(self._paint_ops(layer, renderer))

    def set_filter(self, layer: Layer, renderer: str) -> None:
        for map_id, base in self._targets(layer, renderer):
            if is_builtin(layer) and base is None:
                continue
            self._emit(
                [
                    {
                        "op": "filter",
                        "id": map_id,
                        "filter": filter_expression(layer.filters, base),
                    }
                ]
            )

    def reorder(self, ordered_layer_ids: list[str]) -> None:
        ids: list[str] = []
        for layer_id in ordered_layer_ids:
            layer = self._manager.layer(layer_id)
            for renderer in layer.renderers:
                ids += [map_id for map_id, _ in self._targets(layer, renderer)]
        self._emit([{"op": "order", "ids": ids}])

    # -- traducción ---------------------------------------------------------

    def _targets(
        self, layer: Layer, renderer: str
    ) -> list[tuple[str, list[Any] | None]]:
        if is_builtin(layer):
            spec = BUILTIN_LAYERS[layer.metadata["builtin"]]
            bases = spec.get("base_filters", {})
            return [
                (map_id, bases.get(map_id))
                for map_id, _ in spec["renderers"].get(renderer, [])
            ]
        return [(f"{layer.id}-{renderer}", None)]

    def _opacity_ops(self, layer: Layer, renderer: str) -> list[LayerOp]:
        visible = self._visible.get(layer.id, layer.visible)
        opacity = self._opacity.get(layer.id, layer.opacity) if visible else 0.0
        if is_builtin(layer):
            spec = BUILTIN_LAYERS[layer.metadata["builtin"]]
            pairs = spec["renderers"].get(renderer, [])
        else:
            pairs = [(f"{layer.id}-{renderer}", _OPACITY_PROPERTY[renderer])]
        return [
            {"op": "paint", "id": map_id, "property": prop, "value": opacity}
            for map_id, prop in pairs
        ]

    def _source_id(self, layer: Layer) -> str:
        for source_id in layer.source_ids:
            maplibre_id = self._manager.sources.get(source_id).metadata.get("maplibre")
            if maplibre_id in DERIVABLE_SOURCES:
                return str(maplibre_id)
        raise LayerError(f"La capa {layer.name} no tiene una fuente GeoJSON del mapa")

    def _derived_spec(self, layer: Layer, renderer: str) -> dict[str, Any]:
        kind = {
            "marker": "circle",
            "label": "symbol",
            "line": "line",
            "outline": "line",
            "fill": "fill",
        }.get(renderer)
        if kind is None:
            raise LayerError(f"Representación no soportada: {renderer}")
        spec: dict[str, Any] = {
            "id": f"{layer.id}-{renderer}",
            "type": kind,
            "source": self._source_id(layer),
            "paint": {},
            "layout": {"visibility": "visible" if layer.visible else "none"},
        }
        if kind == "symbol":
            spec["layout"].update(
                {
                    "text-field": ["get", layer.labels.get("field", "nombre")],
                    "text-font": _GLYPH_FONT,
                    "text-size": 11,
                }
            )
        expression = filter_expression(layer.filters)
        if expression:
            spec["filter"] = expression
        spec["paint"] = {
            item["property"]: item["value"] for item in self._paint_ops(layer, renderer)
        }
        spec["paint"][_OPACITY_PROPERTY[renderer]] = layer.opacity
        return spec

    def _paint_ops(self, layer: Layer, renderer: str) -> list[LayerOp]:
        style = layer.style
        color = str(style.get("color", "#176B50"))
        values: dict[str, Any]
        if renderer == "marker":
            values = {
                "circle-color": color,
                "circle-radius": float(style.get("size", 6)),
                "circle-stroke-color": "#FFFFFF",
                "circle-stroke-width": 1,
            }
        elif renderer == "line":
            values = {"line-color": color, "line-width": float(style.get("width", 2))}
        elif renderer == "outline":
            values = {
                "line-color": str(style.get("outlineColor", color)),
                "line-width": float(style.get("outlineWidth", 1)),
            }
        elif renderer == "fill":
            values = {"fill-color": str(style.get("fillColor", color))}
        else:
            values = {
                "text-color": color,
                "text-halo-color": "#FFFFFF",
                "text-halo-width": 1.2,
            }
        return [
            {
                "op": "paint",
                "id": f"{layer.id}-{renderer}",
                "property": key,
                "value": value,
            }
            for key, value in values.items()
        ]
