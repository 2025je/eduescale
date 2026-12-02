import base64
import hashlib
import hmac
import json
import os
import tarfile
import tempfile
from io import BytesIO
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_MANIFEST = PROJECT_ROOT / "package.json"
VENDOR_DIRECTORY = PROJECT_ROOT / "eduescale" / "gui" / "assets" / "maplibre" / "vendor"
PACKAGE_NAME = "maplibre-gl"
REGISTRY_URL = "https://registry.npmjs.org"
ASSET_MEMBERS = {
    "maplibre-gl.js": "package/dist/maplibre-gl.js",
    "maplibre-gl.css": "package/dist/maplibre-gl.css",
    "LICENSE.txt": "package/LICENSE.txt",
}


def _download(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "eduescale-maplibre-updater"})
    with urlopen(request, timeout=60) as response:
        return response.read()


def _verify_integrity(tarball: bytes, integrity: str) -> None:
    expected = None
    for entry in integrity.split():
        algorithm, separator, encoded_digest = entry.partition("-")
        if separator and algorithm == "sha512":
            expected = encoded_digest
            break
    if expected is None:
        raise ValueError("The npm package metadata has no SHA-512 integrity value.")

    actual = base64.b64encode(hashlib.sha512(tarball).digest()).decode("ascii")
    if not hmac.compare_digest(actual, expected):
        raise ValueError("The downloaded MapLibre archive failed its SHA-512 check.")


def _read_assets(tarball: bytes, version: str) -> dict[str, bytes]:
    assets: dict[str, bytes] = {}
    with tarfile.open(fileobj=BytesIO(tarball), mode="r:gz") as archive:
        for filename, member_name in ASSET_MEMBERS.items():
            member = archive.getmember(member_name)
            if not member.isfile():
                raise ValueError(
                    f"Expected a regular file in the npm archive: {member_name}"
                )
            contents = archive.extractfile(member)
            if contents is None:
                raise ValueError(
                    f"Could not read the npm archive member: {member_name}"
                )
            assets[filename] = contents.read()

    expected_header = f"blob/v{version}/LICENSE.txt".encode()
    if expected_header not in assets["maplibre-gl.js"][:300]:
        raise ValueError(
            f"The downloaded JavaScript bundle does not identify MapLibre {version}."
        )
    return assets


def _replace_assets(assets: dict[str, bytes]) -> None:
    with tempfile.TemporaryDirectory(dir=VENDOR_DIRECTORY) as temporary_directory:
        staged_files = []
        for filename, contents in assets.items():
            target_path = VENDOR_DIRECTORY / filename
            existing_contents = target_path.read_bytes()
            line_ending = b"\r\n" if b"\r\n" in existing_contents else b"\n"
            contents = contents.replace(b"\r\n", b"\n").replace(b"\n", line_ending)
            staged_path = Path(temporary_directory) / filename
            staged_path.write_bytes(contents)
            staged_files.append((staged_path, target_path))

        for staged_path, target_path in staged_files:
            os.replace(staged_path, target_path)


def main() -> None:
    manifest = json.loads(PACKAGE_MANIFEST.read_text(encoding="utf-8"))
    version = manifest["devDependencies"][PACKAGE_NAME]
    metadata_url = f"{REGISTRY_URL}/{quote(PACKAGE_NAME)}/{quote(version)}"
    metadata = json.loads(_download(metadata_url))
    if metadata.get("name") != PACKAGE_NAME or metadata.get("version") != version:
        raise ValueError(
            f"npm returned unexpected metadata for {PACKAGE_NAME}@{version}."
        )

    distribution = metadata["dist"]
    tarball_url = distribution["tarball"]
    parsed_url = urlsplit(tarball_url)
    if parsed_url.scheme != "https" or parsed_url.hostname != "registry.npmjs.org":
        raise ValueError(
            "The npm package tarball must be hosted by registry.npmjs.org."
        )

    tarball = _download(tarball_url)
    _verify_integrity(tarball, distribution["integrity"])
    assets = _read_assets(tarball, version)
    _replace_assets(assets)
    print(f"Updated vendored {PACKAGE_NAME} assets to {version}.")


if __name__ == "__main__":
    main()
