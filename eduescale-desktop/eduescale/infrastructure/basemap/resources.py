from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

CONTENT_TYPES = {
    ".pbf": "application/x-protobuf",
    ".json": "application/json",
    ".png": "image/png",
}
PMTILES_NAME = "peru.pmtiles"


def read_resource(
    directory: Path, url_path: str, query: str = ""
) -> tuple[bytes, str] | None:
    """Read a basemap file, or the byte slice requested by ``offset`` and ``length``."""
    root = directory.resolve()
    target = (root / unquote(url_path).lstrip("/")).resolve()
    if root not in target.parents or not target.is_file():
        return None
    arguments = parse_qs(query)
    try:
        if "offset" in arguments:
            offset = int(arguments["offset"][0])
            length = int(arguments["length"][0])
            if offset < 0 or length < 0:
                return None
            with target.open("rb") as source:
                source.seek(offset)
                data = source.read(length)
        else:
            data = target.read_bytes()
    except (KeyError, ValueError, OSError):
        return None
    return data, CONTENT_TYPES.get(target.suffix, "application/octet-stream")


def read_url(directory: Path, url: str) -> tuple[bytes, str] | None:
    parts = urlsplit(url)
    return read_resource(directory, parts.path, parts.query)
