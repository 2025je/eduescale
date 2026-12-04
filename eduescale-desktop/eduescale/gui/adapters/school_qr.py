from base64 import b64encode
from io import BytesIO

import segno

from eduescale.infrastructure.navigation import google_maps_url, waze_url


def _qr_image_url(link: str) -> str:
    buffer = BytesIO()
    segno.make(link, error="m", micro=False).save(buffer, kind="png", scale=4, border=4)
    return "data:image/png;base64," + b64encode(buffer.getvalue()).decode("ascii")


def school_navigation_qr_codes(details: dict) -> dict[str, str]:
    google = google_maps_url(details)
    waze = waze_url(details)
    if google is None or waze is None:
        return {}
    return {"googleMaps": _qr_image_url(google), "waze": _qr_image_url(waze)}
