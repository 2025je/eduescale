import bisect
import gzip
import math
import struct
import zlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import httpx

from eduescale.application.errors import SearchCancelled

HEADER_STRUCT = struct.Struct("<7sB11Q6B4iBii")
HEADER_LENGTH = HEADER_STRUCT.size
ROOT_BUDGET = 16384 - HEADER_LENGTH
COMPRESSION_NONE = 1
COMPRESSION_GZIP = 2
MAX_RANGE_GAP = 64 * 1024
MAX_RANGE_SIZE = 16 * 1024 * 1024
MAX_DIRECTORY_ENTRIES = 1_000_000
MAX_DIRECTORY_SIZE = 10 + 40 * MAX_DIRECTORY_ENTRIES
MAX_UINT64 = (1 << 64) - 1
WORKERS = 8
RETRIES = 3
USER_AGENT = "EduEscaleDesktop/1.0 (+https://github.com/2025je/eduescale)"


@dataclass
class Header:
    root_offset: int
    root_length: int
    metadata_offset: int
    metadata_length: int
    leaf_offset: int
    leaf_length: int
    data_offset: int
    data_length: int
    addressed_tiles: int
    tile_entries: int
    tile_contents: int
    clustered: int
    internal_compression: int
    tile_compression: int
    tile_type: int
    min_zoom: int
    max_zoom: int
    min_lon_e7: int
    min_lat_e7: int
    max_lon_e7: int
    max_lat_e7: int
    center_zoom: int
    center_lon_e7: int
    center_lat_e7: int

    @classmethod
    def parse(cls, data: bytes) -> "Header":
        if len(data) < HEADER_LENGTH:
            raise ValueError("El encabezado PMTiles está incompleto.")
        magic, version, *values = HEADER_STRUCT.unpack(data[:HEADER_LENGTH])
        if magic != b"PMTiles" or version != 3:
            raise ValueError("El archivo no es un PMTiles versión 3.")
        return cls(*values)

    def serialize(self) -> bytes:
        values = tuple(self.__dict__.values())
        return HEADER_STRUCT.pack(b"PMTiles", 3, *values)


@dataclass
class Entry:
    tile_id: int
    offset: int
    length: int
    run_length: int


def read_varint(data: bytes, position: int) -> tuple[int, int]:
    if position < 0:
        raise ValueError("La posición del varint PMTiles no es válida.")
    result = 0
    for index in range(10):
        if position >= len(data):
            raise ValueError("El varint PMTiles está incompleto.")
        byte = data[position]
        position += 1
        if index == 9 and byte > 1:
            raise ValueError("El varint PMTiles excede 64 bits.")
        result |= (byte & 0x7F) << (7 * index)
        if byte < 0x80:
            return result, position
    raise ValueError("El varint PMTiles es demasiado largo.")


def write_varint(value: int) -> bytes:
    output = bytearray()
    while value > 0x7F:
        output.append((value & 0x7F) | 0x80)
        value >>= 7
    output.append(value)
    return bytes(output)


def decompress(data: bytes, compression: int) -> bytes:
    if compression == COMPRESSION_NONE:
        return data
    if compression == COMPRESSION_GZIP:
        return zlib.decompress(data, zlib.MAX_WBITS | 32)
    raise ValueError("La compresión del archivo PMTiles no es compatible.")


def decompress_directory(data: bytes, compression: int) -> bytes:
    if compression == COMPRESSION_NONE:
        result = data
    elif compression == COMPRESSION_GZIP:
        try:
            decoder = zlib.decompressobj(zlib.MAX_WBITS | 32)
            result = decoder.decompress(data, MAX_DIRECTORY_SIZE + 1)
        except zlib.error as error:
            raise ValueError(
                "El directorio PMTiles comprimido no es válido."
            ) from error
        if len(result) > MAX_DIRECTORY_SIZE or decoder.unconsumed_tail:
            raise ValueError("El directorio PMTiles es demasiado grande.")
        if not decoder.eof:
            raise ValueError("El directorio PMTiles comprimido está incompleto.")
        if decoder.unused_data:
            raise ValueError(
                "El directorio PMTiles comprimido contiene datos adicionales."
            )
    else:
        raise ValueError("La compresión del archivo PMTiles no es compatible.")
    if len(result) > MAX_DIRECTORY_SIZE:
        raise ValueError("El directorio PMTiles es demasiado grande.")
    return result


def parse_directory(data: bytes) -> list[Entry]:
    count, position = read_varint(data, 0)
    if count > MAX_DIRECTORY_ENTRIES:
        raise ValueError("El directorio PMTiles tiene demasiadas entradas.")
    if count > (len(data) - position) // 4:
        raise ValueError("El directorio PMTiles está incompleto.")
    tile_ids: list[int] = []
    last = 0
    for index in range(count):
        delta, position = read_varint(data, position)
        if (index and delta == 0) or delta > MAX_UINT64 - last:
            raise ValueError(
                "Los identificadores del directorio PMTiles no son válidos."
            )
        last += delta
        tile_ids.append(last)
    run_lengths = []
    for _ in range(count):
        value, position = read_varint(data, position)
        run_lengths.append(value)
    lengths = []
    for _ in range(count):
        value, position = read_varint(data, position)
        if value == 0:
            raise ValueError(
                "La longitud de una entrada del directorio PMTiles es cero."
            )
        lengths.append(value)
    entries: list[Entry] = []
    for index in range(count):
        value, position = read_varint(data, position)
        if value == 0:
            if index == 0:
                raise ValueError(
                    "El primer offset del directorio PMTiles no es válido."
                )
            offset = entries[index - 1].offset + entries[index - 1].length
        else:
            offset = value - 1
        if lengths[index] > MAX_UINT64 - offset:
            raise ValueError("El offset del directorio PMTiles excede 64 bits.")
        if run_lengths[index] and run_lengths[index] - 1 > MAX_UINT64 - tile_ids[index]:
            raise ValueError(
                "El rango de teselas del directorio PMTiles excede 64 bits."
            )
        if index and entries[-1].run_length > tile_ids[index] - entries[-1].tile_id:
            raise ValueError("Las entradas del directorio PMTiles se superponen.")
        entries.append(
            Entry(tile_ids[index], offset, lengths[index], run_lengths[index])
        )
    if position != len(data):
        raise ValueError("El directorio PMTiles contiene datos adicionales.")
    return entries


def serialize_directory(entries: list[Entry]) -> bytes:
    output = bytearray(write_varint(len(entries)))
    last = 0
    for entry in entries:
        output += write_varint(entry.tile_id - last)
        last = entry.tile_id
    for entry in entries:
        output += write_varint(entry.run_length)
    for entry in entries:
        output += write_varint(entry.length)
    for index, entry in enumerate(entries):
        previous = entries[index - 1] if index else None
        if previous and entry.offset == previous.offset + previous.length:
            output += write_varint(0)
        else:
            output += write_varint(entry.offset + 1)
    return bytes(output)


def zxy_to_tile_id(zoom: int, x: int, y: int) -> int:
    accumulated = ((1 << (2 * zoom)) - 1) // 3
    side = 1 << zoom
    distance = 0
    half = side // 2
    while half > 0:
        rx = 1 if x & half else 0
        ry = 1 if y & half else 0
        distance += half * half * ((3 * rx) ^ ry)
        if ry == 0:
            if rx == 1:
                x = side - 1 - x
                y = side - 1 - y
            x, y = y, x
        half //= 2
    return accumulated + distance


def wanted_tile_ids(
    bounds: tuple[float, float, float, float], max_zoom: int
) -> list[int]:
    west, south, east, north = bounds
    identifiers: list[int] = []
    for zoom in range(max_zoom + 1):
        count = 1 << zoom

        def column(longitude: float, count: int = count) -> int:
            return min(count - 1, max(0, int((longitude + 180) / 360 * count)))

        def row(latitude: float, count: int = count) -> int:
            value = (1 - math.asinh(math.tan(math.radians(latitude))) / math.pi) / 2
            return min(count - 1, max(0, int(value * count)))

        for x in range(column(west), column(east) + 1):
            for y in range(row(north), row(south) + 1):
                identifiers.append(zxy_to_tile_id(zoom, x, y))
    identifiers.sort()
    return identifiers


class RangeReader:
    def __init__(self, url: str):
        self.url = url
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT}, timeout=60, follow_redirects=True
        )

    def read(self, offset: int, length: int) -> bytes:
        headers = {"Range": f"bytes={offset}-{offset + length - 1}"}
        for attempt in range(RETRIES):
            try:
                response = self._client.get(self.url, headers=headers)
                if response.status_code != 206:
                    raise ValueError(
                        "El servidor del mapa no admite descargas parciales."
                    )
                return response.content
            except (httpx.HTTPError, ValueError):
                if attempt == RETRIES - 1:
                    raise
        raise AssertionError("unreachable")


@dataclass
class ExtractPlan:
    header: Header
    metadata: bytes
    entries: list[Entry]
    blobs: list[tuple[int, int]]
    ranges: list[tuple[int, int, list[tuple[int, int]]]]
    data_length: int


def _has_wanted(wanted: list[int], low: int, high: int) -> bool:
    index = bisect.bisect_left(wanted, low)
    return index < len(wanted) and wanted[index] < high


def plan_extract(
    reader: RangeReader,
    bounds: tuple[float, float, float, float],
    max_zoom: int,
    cancelled: Callable[[], bool],
) -> ExtractPlan:
    first = reader.read(0, 16384)
    header = Header.parse(first)
    if (
        header.root_offset < HEADER_LENGTH
        or header.root_length == 0
        or header.root_offset + header.root_length > min(len(first), 16384)
    ):
        raise ValueError("El directorio raíz PMTiles está incompleto o fuera de rango.")
    root = decompress_directory(
        first[header.root_offset : header.root_offset + header.root_length],
        header.internal_compression,
    )
    metadata = decompress(
        reader.read(header.metadata_offset, header.metadata_length),
        header.internal_compression,
    )
    wanted = wanted_tile_ids(bounds, max_zoom)
    upper = 1 << 62
    found: list[Entry] = []
    seen_leaves: set[tuple[int, int]] = set()
    level: list[tuple[list[Entry], int]] = [(parse_directory(root), upper)]
    with ThreadPoolExecutor(max_workers=WORKERS) as executor:
        while level:
            if cancelled():
                raise SearchCancelled
            leaves: list[tuple[Entry, int]] = []
            for entries, limit in level:
                for index, entry in enumerate(entries):
                    section_length = (
                        header.data_length if entry.run_length else header.leaf_length
                    )
                    if (
                        entry.offset > section_length
                        or entry.length > section_length - entry.offset
                    ):
                        raise ValueError(
                            "Una entrada del directorio PMTiles está fuera de rango."
                        )
                    end = (
                        entries[index + 1].tile_id
                        if index + 1 < len(entries)
                        else limit
                    )
                    if entry.run_length > 0:
                        if _has_wanted(
                            wanted, entry.tile_id, entry.tile_id + entry.run_length
                        ):
                            found.append(entry)
                    elif _has_wanted(wanted, entry.tile_id, end):
                        leaf = (entry.offset, entry.length)
                        if leaf in seen_leaves:
                            raise ValueError(
                                "El directorio PMTiles contiene referencias repetidas."
                            )
                        seen_leaves.add(leaf)
                        leaves.append((entry, end))

            def fetch(item: tuple[Entry, int]) -> tuple[list[Entry], int]:
                entry, end = item
                data = reader.read(header.leaf_offset + entry.offset, entry.length)
                if len(data) != entry.length:
                    raise ValueError(
                        "El directorio PMTiles descargado está incompleto."
                    )
                return parse_directory(
                    decompress_directory(data, header.internal_compression)
                ), end

            level = list(executor.map(fetch, leaves))

    found.sort(key=lambda entry: entry.tile_id)
    blobs = sorted({(entry.offset, entry.length) for entry in found})
    ranges: list[tuple[int, int, list[tuple[int, int]]]] = []
    for offset, length in blobs:
        if ranges:
            start, end, members = ranges[-1]
            if (
                offset - end <= MAX_RANGE_GAP
                and offset + length - start <= MAX_RANGE_SIZE
            ):
                members.append((offset, length))
                ranges[-1] = (start, max(end, offset + length), members)
                continue
        ranges.append((offset, offset + length, [(offset, length)]))
    return ExtractPlan(
        header, metadata, found, blobs, ranges, sum(length for _, length in blobs)
    )


def _build_directories(entries: list[Entry]) -> tuple[bytes, bytes]:
    def pack(chunk: list[Entry]) -> bytes:
        return gzip.compress(serialize_directory(chunk), mtime=0)

    root = pack(entries)
    if len(root) <= ROOT_BUDGET:
        return root, b""
    leaf_size = 4096
    while True:
        leaves = bytearray()
        pointers: list[Entry] = []
        for start in range(0, len(entries), leaf_size):
            chunk = entries[start : start + leaf_size]
            packed = pack(chunk)
            pointers.append(Entry(chunk[0].tile_id, len(leaves), len(packed), 0))
            leaves += packed
        root = pack(pointers)
        if len(root) <= ROOT_BUDGET:
            return root, bytes(leaves)
        leaf_size *= 2


def write_extract(
    reader: RangeReader,
    plan: ExtractPlan,
    target: Path,
    bounds: tuple[float, float, float, float],
    max_zoom: int,
    cancelled: Callable[[], bool],
    progress: Callable[[int, int], None],
) -> None:
    new_offsets: dict[tuple[int, int], int] = {}
    position = 0
    for blob in plan.blobs:
        new_offsets[blob] = position
        position += blob[1]
    entries = [
        Entry(
            entry.tile_id,
            new_offsets[(entry.offset, entry.length)],
            entry.length,
            entry.run_length,
        )
        for entry in plan.entries
    ]
    root, leaves = _build_directories(entries)
    metadata = gzip.compress(plan.metadata, mtime=0)
    source = plan.header
    west, south, east, north = bounds
    root_offset = HEADER_LENGTH
    metadata_offset = root_offset + len(root)
    leaf_offset = metadata_offset + len(metadata)
    data_offset = leaf_offset + len(leaves)
    header = Header(
        root_offset, len(root), metadata_offset, len(metadata),
        leaf_offset, len(leaves), data_offset, plan.data_length,
        sum(entry.run_length for entry in plan.entries), len(entries), len(plan.blobs),
        source.clustered, COMPRESSION_GZIP, source.tile_compression, source.tile_type,
        0, max_zoom,
        round(west * 1e7), round(south * 1e7), round(east * 1e7), round(north * 1e7),
        5, round((west + east) / 2 * 1e7), round((south + north) / 2 * 1e7),
    )  # fmt: skip

    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    done = 0
    progress(0, plan.data_length)

    def fetch(item: tuple[int, int, list[tuple[int, int]]]) -> tuple[int, bytes]:
        start, end, _ = item
        return start, reader.read(source.data_offset + start, end - start)

    try:
        with partial.open("wb") as output, ThreadPoolExecutor(WORKERS) as executor:
            output.write(header.serialize() + root + metadata + leaves)
            window = WORKERS * 2
            for index in range(0, len(plan.ranges), window):
                if cancelled():
                    raise SearchCancelled
                batch = plan.ranges[index : index + window]
                for item, (start, data) in zip(batch, executor.map(fetch, batch)):
                    for offset, length in item[2]:
                        output.write(data[offset - start : offset - start + length])
                        done += length
                    progress(done, plan.data_length)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
