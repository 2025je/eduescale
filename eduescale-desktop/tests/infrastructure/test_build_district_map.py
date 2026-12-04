import pytest

shapely = pytest.importorskip("shapely")
from shapely.geometry import MultiPolygon, Polygon

from scripts.geo.build_district_map import read_geopackage_geometry

SQUARE = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0), (0.0, 0.0)]
HOLE = [(1.0, 1.0), (1.0, 2.0), (2.0, 2.0), (2.0, 1.0), (1.0, 1.0)]
OTHER = [(10.0, 10.0), (12.0, 10.0), (12.0, 12.0), (10.0, 10.0)]


def _blob(geometry, byte_order=1, envelope=b"", envelope_type=0):
    header = b"GP" + bytes([0, (envelope_type << 1) | byte_order]) + bytes(4)
    return header + envelope + shapely.to_wkb(geometry, byte_order=byte_order)


@pytest.mark.parametrize("byte_order", [0, 1])
def test_reads_polygon_rings_in_source_order(byte_order):
    blob = _blob(Polygon(SQUARE, [HOLE]), byte_order)

    assert read_geopackage_geometry(blob) == [[SQUARE, HOLE]]


def test_flattens_multipolygons_and_skips_the_envelope():
    geometry = MultiPolygon([Polygon(SQUARE), Polygon(OTHER)])
    blob = _blob(geometry, envelope=bytes(32), envelope_type=1)

    assert read_geopackage_geometry(blob) == [[SQUARE], [OTHER]]


def test_rejects_blobs_without_a_geopackage_header():
    with pytest.raises(ValueError, match="cabecera GeoPackage"):
        read_geopackage_geometry(b"XX" + bytes(10))
