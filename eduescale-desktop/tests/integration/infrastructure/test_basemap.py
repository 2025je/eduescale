import gzip

import httpx
import pytest

from eduescale.application.errors import SearchCancelled
from eduescale.infrastructure.basemap.pmtiles import (
    COMPRESSION_GZIP,
    COMPRESSION_NONE,
    HEADER_LENGTH,
    Entry,
    Header,
    RangeReader,
    decompress,
    decompress_directory,
    parse_directory,
    plan_extract,
    read_varint,
    serialize_directory,
    write_extract,
    write_varint,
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


@pytest.mark.parametrize(
    "data",
    [b"", b"\x80", b"\x80" * 10, b"\xff" * 9 + b"\x02"],
)
def test_varint_rejects_truncation_overlength_and_overflow(data):
    with pytest.raises(ValueError, match="varint"):
        read_varint(data, 0)


def test_varint_accepts_uint64_maximum():
    data = b"\xff" * 9 + b"\x01"
    assert read_varint(data, 0) == ((1 << 64) - 1, len(data))


def test_varint_rejects_negative_position():
    with pytest.raises(ValueError, match="varint"):
        read_varint(b"\x00", -1)


@pytest.mark.parametrize(
    "data",
    [
        b"\x02\x00\x01\x01",
        b"\x01\x00\x01\x01\x00",
        b"\x01\x00\x01\x00\x01",
        b"\x02\x00\x00\x01\x01\x01\x01\x01\x00",
        b"\x02\x00\x01\x02\x01\x01\x01\x01\x00",
        b"\x01\x00\x01\x01\x01\x00",
        write_varint(1_000_001),
        b"\x02" + write_varint((1 << 64) - 1) + b"\x01\x01\x01\x01\x01\x01\x01",
        b"\x01\x00\x01\x02" + write_varint((1 << 64) - 1),
    ],
)
def test_directory_rejects_malformed_entries(data):
    with pytest.raises(ValueError, match="directorio|varint"):
        parse_directory(data)


def test_directory_decompression_rejects_oversized_and_truncated_data(mocker):
    mocker.patch(
        "eduescale.infrastructure.basemap.pmtiles.MAX_DIRECTORY_SIZE",
        16,
    )
    with pytest.raises(ValueError, match="directorio"):
        decompress_directory(gzip.compress(b"x" * 17), COMPRESSION_GZIP)
    with pytest.raises(ValueError, match="directorio"):
        decompress_directory(gzip.compress(b"valid")[:-2], COMPRESSION_GZIP)
    with pytest.raises(ValueError, match="directorio"):
        decompress_directory(b"invalid gzip", COMPRESSION_GZIP)
    with pytest.raises(ValueError, match="directorio"):
        decompress_directory(gzip.compress(b"valid") + b"extra", COMPRESSION_GZIP)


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


class BytesReader:
    def __init__(self, data):
        self.data = data
        self.reads = []

    def read(self, offset, length):
        self.reads.append((offset, length))
        return self.data[offset : offset + length]


def source_archive():
    leaf = gzip.compress(
        serialize_directory([Entry(0, 0, 2, 1), Entry(1, 4, 3, 1), Entry(2, 9, 3, 1)])
    )
    root = gzip.compress(serialize_directory([Entry(0, 0, len(leaf), 0)]))
    metadata = gzip.compress(b'{"name":"test"}')
    root_offset = HEADER_LENGTH
    metadata_offset = root_offset + len(root)
    leaf_offset = metadata_offset + len(metadata)
    data_offset = leaf_offset + len(leaf)
    header = Header(
        root_offset, len(root), metadata_offset, len(metadata), leaf_offset, len(leaf),
        data_offset, 12, 3, 3, 3, 1, COMPRESSION_GZIP, COMPRESSION_GZIP, 1, 0, 1,
        -1800000000, -850000000, 1800000000, 850000000, 0, 0, 0,
    )  # fmt: skip
    return header.serialize() + root + metadata + leaf + b"AA--BBB--CCC"


def test_extract_rejects_truncated_root_directory():
    archive = source_archive()
    header = Header.parse(archive)
    header.root_length = 16384
    reader = BytesReader(header.serialize() + archive[HEADER_LENGTH:])

    with pytest.raises(ValueError, match="directorio raíz"):
        plan_extract(reader, (-170, 1, -100, 60), 1, lambda: False)


def test_extract_rejects_entries_outside_tile_data():
    archive = source_archive()
    header = Header.parse(archive)
    header.data_length = 1
    reader = BytesReader(header.serialize() + archive[HEADER_LENGTH:])

    with pytest.raises(ValueError, match="fuera de rango"):
        plan_extract(reader, (-170, 1, -100, 60), 1, lambda: False)


def test_extract_rejects_short_leaf_response():
    archive = source_archive()
    header = Header.parse(archive)

    class ShortLeafReader(BytesReader):
        def read(self, offset, length):
            data = super().read(offset, length)
            return data[:-1] if offset == header.leaf_offset else data

    with pytest.raises(ValueError, match="descargado está incompleto"):
        plan_extract(ShortLeafReader(archive), (-170, 1, -100, 60), 1, lambda: False)


def test_extract_rejects_recursive_leaf_directory():
    directory = serialize_directory([Entry(0, 0, 5, 0)])
    header = Header.parse(source_archive())
    header.internal_compression = COMPRESSION_NONE
    header.root_offset = HEADER_LENGTH
    header.root_length = len(directory)
    header.metadata_offset = HEADER_LENGTH + len(directory)
    header.metadata_length = 2
    header.leaf_offset = header.metadata_offset + header.metadata_length
    header.leaf_length = len(directory)
    header.data_offset = header.leaf_offset + header.leaf_length
    header.data_length = 0
    reader = BytesReader(header.serialize() + directory + b"{}" + directory)

    with pytest.raises(ValueError, match="referencias repetidas"):
        plan_extract(reader, (-170, 1, -100, 60), 1, lambda: False)


def test_extract_selects_tiles_from_leaf_and_writes_readable_archive(tmp_path):
    reader = BytesReader(source_archive())
    bounds = (-170, 1, -100, 60)
    plan = plan_extract(reader, bounds, 1, lambda: False)

    assert plan.entries == [Entry(0, 0, 2, 1), Entry(1, 4, 3, 1)]
    assert plan.ranges == [(0, 7, [(0, 2), (4, 3)])]
    target = tmp_path / "maps" / "extract.pmtiles"
    progress = []
    write_extract(
        reader, plan, target, bounds, 1, lambda: False, lambda *p: progress.append(p)
    )

    output = target.read_bytes()
    header = Header.parse(output)
    root = decompress(
        output[header.root_offset : header.root_offset + header.root_length],
        header.internal_compression,
    )
    assert parse_directory(root) == [Entry(0, 0, 2, 1), Entry(1, 2, 3, 1)]
    assert (
        decompress(
            output[
                header.metadata_offset : header.metadata_offset + header.metadata_length
            ],
            header.internal_compression,
        )
        == b'{"name":"test"}'
    )
    assert output[header.data_offset :] == b"AABBB"
    assert (header.addressed_tiles, header.tile_entries, header.tile_contents) == (
        2,
        2,
        2,
    )
    assert progress == [(0, 5), (5, 5)]
    assert not target.with_name(target.name + ".part").exists()


def test_cancelled_extract_preserves_existing_file_and_cleans_partial(tmp_path):
    reader = BytesReader(source_archive())
    bounds = (-170, 1, -100, 60)
    with pytest.raises(SearchCancelled):
        plan_extract(reader, bounds, 1, lambda: True)
    plan = plan_extract(reader, bounds, 1, lambda: False)
    target = tmp_path / "extract.pmtiles"
    target.write_bytes(b"existing")

    with pytest.raises(SearchCancelled):
        write_extract(reader, plan, target, bounds, 1, lambda: True, lambda *_: None)

    assert target.read_bytes() == b"existing"
    assert not target.with_name(target.name + ".part").exists()


def test_range_reader_retries_transient_errors_and_requires_partial_response(mocker):
    reader = RangeReader("https://example.test/map.pmtiles")
    try:
        get = mocker.patch.object(
            reader._client,
            "get",
            side_effect=[
                httpx.ConnectError("offline"),
                httpx.Response(200),
                httpx.Response(206, content=b"abc"),
            ],
        )
        assert reader.read(4, 3) == b"abc"
        assert get.call_count == 3
        get.assert_called_with(reader.url, headers={"Range": "bytes=4-6"})
        get.side_effect = [httpx.Response(200)] * 3
        with pytest.raises(ValueError, match="descargas parciales"):
            reader.read(0, 1)
    finally:
        reader._client.close()


def test_header_and_compression_reject_invalid_data():
    with pytest.raises(ValueError, match="incompleto"):
        Header.parse(b"short")
    with pytest.raises(ValueError, match="versión 3"):
        Header.parse(b"invalid" + source_archive()[7:HEADER_LENGTH])
    with pytest.raises(ValueError, match="compresión"):
        decompress(b"data", 99)
