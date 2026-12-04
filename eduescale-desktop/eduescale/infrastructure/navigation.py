from collections.abc import Mapping


def _coordinates(item: Mapping[str, object]) -> tuple[int | float, int | float] | None:
    latitude = item.get("latitud")
    longitude = item.get("longitud")
    if (
        isinstance(latitude, bool)
        or not isinstance(latitude, (int, float))
        or not -90 <= latitude <= 90
        or isinstance(longitude, bool)
        or not isinstance(longitude, (int, float))
        or not -180 <= longitude <= 180
    ):
        return None
    return latitude, longitude


def google_maps_url(item: Mapping[str, object]) -> str | None:
    coordinates = _coordinates(item)
    if coordinates is None:
        return None
    latitude, longitude = coordinates
    return f"https://www.google.com/maps/search/?api=1&query={latitude},{longitude}"


def waze_url(item: Mapping[str, object]) -> str | None:
    coordinates = _coordinates(item)
    if coordinates is None:
        return None
    latitude, longitude = coordinates
    return f"https://waze.com/ul?ll={latitude},{longitude}&navigate=yes"
