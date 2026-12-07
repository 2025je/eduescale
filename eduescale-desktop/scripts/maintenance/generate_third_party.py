"""Generate the notices shown in the About dialog from installed dependencies."""

import json
import re
import sys
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LEGAL_DIRECTORY = PROJECT_ROOT / "eduescale" / "gui" / "assets" / "legal"
OUTPUT_PATH = LEGAL_DIRECTORY / "third_party.json"
LICENSE_PATH = LEGAL_DIRECTORY / "LICENSE.txt"

APPLICATION_LICENSE = "MIT"
APPLICATION_COPYRIGHT = "Copyright (c) 2026 2025je"
FIRST_PARTY_COMPONENTS = frozenset({"eduescale-contracts", "eduescale-downloader"})

CLASSIFIER_LICENSES = {
    "Apache Software License": "Apache-2.0",
    "BSD License": "BSD",
    "MIT License": "MIT",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "Python Software Foundation License": "PSF-2.0",
}
VENDORED_JAVASCRIPT = (
    "maplibre-gl",
    "pmtiles",
    "@protomaps/basemaps",
    "@turf/bbox",
    "@turf/boolean-intersects",
    "@turf/boolean-point-in-polygon",
)
STATIC_COMPONENTS = (
    {
        "name": "Roboto",
        "version": "",
        "license": "OFL-1.1",
        "category": "Fuentes",
        "direct": True,
        "url": "https://github.com/googlefonts/roboto-classic",
    },
    {
        "name": "Material Symbols",
        "version": "",
        "license": "Apache-2.0",
        "category": "Fuentes",
        "direct": True,
        "url": "https://fonts.google.com/icons",
    },
    {
        "name": "Colaboradores de OpenStreetMap",
        "version": "",
        "license": "ODbL-1.0",
        "category": "Datos",
        "direct": True,
        "url": "https://www.openstreetmap.org/copyright",
    },
    {
        "name": "ESCALE (Ministerio de Educación del Perú)",
        "version": "",
        "license": "Datos públicos",
        "category": "Datos",
        "direct": True,
        "url": "https://escale.minedu.gob.pe",
    },
)


def _normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _license_of(package_metadata: metadata.PackageMetadata) -> str:
    expression = package_metadata.get("License-Expression")
    if expression:
        return expression
    text = (package_metadata.get("License") or "").strip()
    if text and len(text) <= 60 and "\n" not in text:
        return text
    for classifier in package_metadata.get_all("Classifier") or []:
        if classifier.startswith("License ::"):
            label = classifier.split(" :: ")[-1]
            return CLASSIFIER_LICENSES.get(label, label)
    return "Sin declarar"


def _homepage_of(package_metadata: metadata.PackageMetadata) -> str:
    homepage = package_metadata.get("Home-page")
    if homepage:
        return homepage
    for entry in package_metadata.get_all("Project-URL") or []:
        label, _, url = entry.partition(",")
        if label.strip().lower() in {"homepage", "home", "source", "repository"}:
            return url.strip()
    return ""


def _runtime_requirements() -> list[Requirement]:
    text = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = re.search(r"^dependencies = \[(.*?)^\]", text, re.DOTALL | re.MULTILINE)
    if block is None:
        raise ValueError("pyproject.toml has no runtime dependencies.")
    return [Requirement(item) for item in re.findall(r'"([^"]+)"', block.group(1))]


def _installed_distribution(requirement: Requirement) -> metadata.Distribution:
    try:
        return metadata.distribution(_normalize_name(requirement.name))
    except metadata.PackageNotFoundError as error:
        raise RuntimeError(
            f"Required dependency {requirement} is not installed; "
            "cannot generate complete third-party notices."
        ) from error


def _python_components(
    requirements: list[Requirement], category: str
) -> list[dict[str, object]]:
    direct = {_normalize_name(item.name) for item in requirements}
    pending = [item for item in requirements if _applies(item)]
    found: dict[str, metadata.Distribution] = {}
    processed: set[tuple[str, frozenset[str]]] = set()
    while pending:
        requirement = pending.pop()
        key = _normalize_name(requirement.name)
        extras = frozenset(requirement.extras)
        if (key, extras) in processed:
            continue
        processed.add((key, extras))
        if key not in found:
            found[key] = _installed_distribution(requirement)
        distribution = found[key]
        pending.extend(
            child
            for child in map(Requirement, distribution.requires or [])
            if any(_applies(child, extra) for extra in extras | {""})
        )
    return [
        {
            "name": distribution.metadata["Name"],
            "version": distribution.version,
            "license": _license_of(distribution.metadata),
            "category": category,
            "direct": key in direct,
            "url": _homepage_of(distribution.metadata),
        }
        for key, distribution in sorted(found.items())
        if key not in FIRST_PARTY_COMPONENTS
    ]


def _applies(requirement: Requirement, extra: str = "") -> bool:
    return requirement.marker is None or requirement.marker.evaluate({"extra": extra})


def _javascript_components() -> list[dict[str, object]]:
    lock = json.loads((PROJECT_ROOT / "package-lock.json").read_text("utf-8"))
    components = []
    for name in VENDORED_JAVASCRIPT:
        package = lock["packages"][f"node_modules/{name}"]
        components.append(
            {
                "name": name,
                "version": package["version"],
                "license": package["license"],
                "category": "JavaScript",
                "direct": True,
                "url": f"https://www.npmjs.com/package/{name}",
            }
        )
    return components


def _application_version() -> str:
    text = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version = "([^"]+)"', text, re.MULTILINE)
    if match is None:
        raise ValueError("pyproject.toml has no version.")
    return match.group(1)


def build_notices() -> dict[str, object]:
    downloader = _installed_distribution(Requirement("eduescale-downloader"))
    contracts = _installed_distribution(Requirement("eduescale-contracts"))
    return {
        "application": {
            "name": "EduEscale",
            "version": _application_version(),
            "license": APPLICATION_LICENSE,
            "copyright": APPLICATION_COPYRIGHT,
        },
        "components": [
            *_python_components(_runtime_requirements(), "Desktop · Python"),
            *_python_components(
                list(map(Requirement, downloader.requires or [])),
                "Downloader · Python",
            ),
            *_python_components(
                list(map(Requirement, contracts.requires or [])),
                "Contracts · Python",
            ),
            *_javascript_components(),
            *STATIC_COMPONENTS,
        ],
    }


def render(notices: dict[str, object]) -> str:
    return json.dumps(notices, ensure_ascii=False, indent=2) + "\n"


def main(arguments: list[str]) -> int:
    content = render(build_notices())
    if "--check" in arguments:
        current = OUTPUT_PATH.read_text(encoding="utf-8")
        if current != content:
            print("third_party.json is out of date; run generate_third_party.py.")
            return 1
        return 0
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(content, encoding="utf-8", newline="\n")
    print(f"Wrote {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
