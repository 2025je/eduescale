import base64

import pytest
import zxingcpp
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from eduescale.gui.adapters.school_qr import school_navigation_qr_codes


def decode_qr(data_url: str, *, size: int | None = None) -> str:
    assert data_url.startswith("data:image/png;base64,")
    image = QImage.fromData(base64.b64decode(data_url.split(",", 1)[1]), "PNG")
    assert not image.isNull()
    if size is not None:
        image = image.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
    image = image.convertToFormat(QImage.Format.Format_Grayscale8)
    view = zxingcpp.ImageView(
        image.bits(),
        image.width(),
        image.height(),
        zxingcpp.ImageFormat.Lum,
        image.bytesPerLine(),
    )
    result = zxingcpp.read_barcode(view)
    assert result is not None
    return result.text


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [
        (-12.1, -77.2),
        (0, 0),
        (89.999999, -179.999999),
        (-89.12345678901234, 179.12345678901234),
    ],
)
def test_codes_resolve_to_correct_coordinates_at_display_size(latitude, longitude):
    codes = school_navigation_qr_codes({"latitud": latitude, "longitud": longitude})

    assert decode_qr(codes["googleMaps"], size=144) == (
        f"https://www.google.com/maps/search/?api=1&query={latitude},{longitude}"
    )
    assert decode_qr(codes["waze"], size=144) == (
        f"https://waze.com/ul?ll={latitude},{longitude}&navigate=yes"
    )


@pytest.mark.parametrize(
    "details",
    [
        {},
        {"latitud": None, "longitud": -77.0},
        {"latitud": 91.0, "longitud": -77.0},
        {"latitud": -12.0, "longitud": float("nan")},
        {"latitud": True, "longitud": -77.0},
    ],
)
def test_invalid_coordinates_do_not_generate_codes(details):
    assert school_navigation_qr_codes(details) == {}
