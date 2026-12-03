import pytest

from eduescale.infrastructure.basemap.pmtiles import (
    Entry,
    parse_directory,
    serialize_directory,
    zxy_to_tile_id,
)
from eduescale.infrastructure.basemap.resources import read_url


@pytest.mark.parametrize(
    ("zoom", "x", "y", "tile_id"),
    [(0, 0, 0, 0), (1, 0, 0, 1), (1, 0, 1, 2), (1, 1, 1, 3), (1, 1, 0, 4)],
)
def test_tile_ids_follow_the_pmtiles_hilbert_order(zoom, x, y, tile_id):
    assert zxy_to_tile_id(zoom, x, y) == tile_id


def test_directory_serialization_round_trips():
    entries = [Entry(0, 0, 10, 1), Entry(1, 10, 20, 3), Entry(9, 10, 20, 1)]

    assert parse_directory(serialize_directory(entries)) == entries


def test_resources_return_byte_slices_and_block_path_traversal(tmp_path):
    directory = tmp_path / "data"
    directory.mkdir()
    (directory / "peru.pmtiles").write_bytes(b"0123456789")
    (tmp_path / "secret.txt").write_text("secret")

    assert read_url(
        directory, "eduescale-map://basemap/peru.pmtiles?offset=2&length=4"
    ) == (
        b"2345",
        "application/octet-stream",
    )
    assert read_url(directory, "eduescale-map://basemap/%2e%2e/secret.txt") is None
    assert (
        read_url(directory, "eduescale-map://basemap/peru.pmtiles?offset=x&length=4")
        is None
    )
