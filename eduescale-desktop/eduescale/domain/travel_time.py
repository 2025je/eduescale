import math

EARTH_RADIUS_KM = 6371.0088


def straight_line_seconds(
    origin: tuple[float, float], destination: tuple[float, float], speed_kmh: float
) -> float:
    if not math.isfinite(speed_kmh) or speed_kmh <= 0:
        raise ValueError("La velocidad debe ser mayor que cero.")
    latitude1, longitude1 = map(math.radians, origin)
    latitude2, longitude2 = map(math.radians, destination)
    haversine = (
        math.sin((latitude2 - latitude1) / 2) ** 2
        + math.cos(latitude1)
        * math.cos(latitude2)
        * math.sin((longitude2 - longitude1) / 2) ** 2
    )
    distance_km = EARTH_RADIUS_KM * 2 * math.asin(math.sqrt(min(1, haversine)))
    return distance_km / speed_kmh * 3600


def straight_line_area(
    origin: tuple[float, float],
    seconds: float,
    speed_kmh: float,
    *,
    bearing_offset: float = 0.0,
) -> dict[str, object]:
    if not math.isfinite(speed_kmh) or speed_kmh <= 0 or seconds <= 0:
        raise ValueError("El tiempo y la velocidad deben ser mayores que cero.")
    latitude, longitude = map(math.radians, origin)
    angular_distance = speed_kmh * seconds / 3600 / EARTH_RADIUS_KM
    ring = []
    for index in range(128):
        bearing = bearing_offset + 2 * math.pi * index / 128
        destination_latitude = math.asin(
            math.sin(latitude) * math.cos(angular_distance)
            + math.cos(latitude) * math.sin(angular_distance) * math.cos(bearing)
        )
        destination_longitude = longitude + math.atan2(
            math.sin(bearing) * math.sin(angular_distance) * math.cos(latitude),
            math.cos(angular_distance)
            - math.sin(latitude) * math.sin(destination_latitude),
        )
        ring.append(
            [math.degrees(destination_longitude), math.degrees(destination_latitude)]
        )
    ring.append(ring[0])
    return {
        "type": "Feature",
        "properties": {},
        "geometry": {"type": "Polygon", "coordinates": [ring]},
    }


def road_extent_circle(
    origin: tuple[float, float], area: dict[str, object]
) -> dict[str, object]:
    features = area.get("features")
    if area.get("type") != "FeatureCollection" or not isinstance(features, list):
        raise ValueError("El área por carretera no tiene polígonos válidos.")
    farthest: tuple[float, float] | None = None
    max_seconds = 0.0
    for feature in features:
        if not isinstance(feature, dict) or not isinstance(
            feature.get("geometry"), dict
        ):
            raise TypeError("El área por carretera no tiene polígonos válidos.")
        geometry = feature["geometry"]
        coordinates = geometry.get("coordinates")
        if not isinstance(coordinates, list) or not coordinates:
            raise ValueError("El área por carretera no tiene polígonos válidos.")
        if geometry.get("type") == "Polygon":
            polygons = [coordinates]
        elif geometry.get("type") == "MultiPolygon":
            polygons = coordinates
        else:
            raise ValueError("El área por carretera no tiene polígonos válidos.")
        for polygon in polygons:
            if (
                not isinstance(polygon, list)
                or not polygon
                or not isinstance(polygon[0], list)
            ):
                raise ValueError("El área por carretera no tiene polígonos válidos.")
            for point in polygon[0]:
                if (
                    not isinstance(point, list)
                    or len(point) < 2
                    or any(
                        isinstance(value, bool)
                        or not isinstance(value, (int, float))
                        or not math.isfinite(value)
                        for value in point[:2]
                    )
                    or not -180 <= point[0] <= 180
                    or not -90 <= point[1] <= 90
                ):
                    raise ValueError(
                        "El área por carretera tiene coordenadas no válidas."
                    )
                destination = (point[1], point[0])
                seconds = straight_line_seconds(origin, destination, 1)
                if seconds > max_seconds:
                    max_seconds = seconds
                    farthest = destination
    if farthest is None:
        raise ValueError("El área por carretera no tiene una extensión válida.")
    latitude1, longitude1 = map(math.radians, origin)
    latitude2, longitude2 = map(math.radians, farthest)
    longitude_delta = longitude2 - longitude1
    bearing = math.atan2(
        math.sin(longitude_delta) * math.cos(latitude2),
        math.cos(latitude1) * math.sin(latitude2)
        - math.sin(latitude1) * math.cos(latitude2) * math.cos(longitude_delta),
    )
    return straight_line_area(origin, max_seconds, 1, bearing_offset=bearing)
