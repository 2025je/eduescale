"""Compile Qt resources with notices generated from the current environment."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree

from scripts.maintenance.generate_third_party import PROJECT_ROOT, build_notices, render
from scripts.maintenance.resource_fingerprint import write_fingerprint

RESOURCE_DIRECTORY = PROJECT_ROOT / "eduescale" / "gui"
RESOURCE_FILE = RESOURCE_DIRECTORY / "resources.qrc"
OUTPUT_FILE = RESOURCE_DIRECTORY / "resources.rcc"
NOTICES_ALIAS = "assets/legal/third_party.json"
MAP_SCRIPTS_PREFIX = "assets/maplibre/generated/"
TURF_ALIAS = "assets/maplibre/vendor/turf/eduescale-geo.js"
# Qt stores source modification times in RCC metadata.
GENERATED_RESOURCE_TIMESTAMP = 946684800


def validate_qml_manifest(
    manifest: ElementTree.ElementTree[ElementTree.Element[str]],
) -> None:
    required = {
        path.relative_to(RESOURCE_DIRECTORY).as_posix()
        for path in (RESOURCE_DIRECTORY / "qml").rglob("*")
        if path.is_file() and (path.suffix == ".qml" or path.name == "qmldir")
    }
    listed = [
        item.text
        for item in manifest.iter("file")
        if item.text is not None and item.text.startswith("qml/")
    ]
    missing = required - set(listed)
    if missing:
        raise ValueError(f"Archivos QML ausentes de resources.qrc: {sorted(missing)}")
    extra = set(listed) - required
    if extra:
        raise ValueError(f"Archivos QML inexistentes en resources.qrc: {sorted(extra)}")
    if len(listed) != len(set(listed)):
        raise ValueError("Hay archivos QML repetidos en resources.qrc.")


def _compile_javascript(directory: Path) -> None:
    subprocess.run(
        [
            "node",
            str(PROJECT_ROOT / "scripts" / "maplibre" / "build.mjs"),
            str(directory / "map"),
        ],
        cwd=PROJECT_ROOT,
        check=True,
    )
    subprocess.run(
        [
            "node",
            str(PROJECT_ROOT / "scripts" / "geo" / "build.mjs"),
            str(directory / "eduescale-geo.js"),
        ],
        cwd=PROJECT_ROOT,
        check=True,
    )


def compile_resources(output: Path = OUTPUT_FILE) -> None:
    manifest = ElementTree.parse(RESOURCE_FILE)
    validate_qml_manifest(manifest)
    with tempfile.TemporaryDirectory(prefix="eduescale-resources-") as directory:
        temporary = Path(directory)
        _compile_javascript(temporary)
        notices = temporary / "third_party.json"
        notices.write_text(render(build_notices()), encoding="utf-8", newline="\n")
        generated_resources = [
            notices,
            temporary / "eduescale-geo.js",
            *temporary.glob("map/*.js"),
        ]
        for resource in generated_resources:
            os.utime(
                resource,
                (GENERATED_RESOURCE_TIMESTAMP, GENERATED_RESOURCE_TIMESTAMP),
            )

        notice_count = 0
        for resource in manifest.iter("file"):
            if resource.text is None:
                raise ValueError("A Qt resource has no source path.")
            alias = resource.get("alias", "")
            if alias == NOTICES_ALIAS:
                resource.text = str(notices)
                notice_count += 1
            elif alias.startswith(MAP_SCRIPTS_PREFIX):
                resource.text = str(
                    temporary / "map" / alias[len(MAP_SCRIPTS_PREFIX) :]
                )
            elif alias == TURF_ALIAS:
                resource.text = str(temporary / "eduescale-geo.js")
            else:
                resource.text = str((RESOURCE_DIRECTORY / resource.text).resolve())
        if notice_count != 1:
            raise ValueError(
                "The Qt manifest must contain exactly one notices resource."
            )
        qrc = temporary / "resources.qrc"
        manifest.write(qrc, encoding="utf-8", xml_declaration=True)
        subprocess.run(
            ["pyside6-rcc", "--binary", str(qrc), "-o", str(output)],
            check=True,
        )
    if output.resolve() == OUTPUT_FILE.resolve():
        write_fingerprint(PROJECT_ROOT)


if __name__ == "__main__":
    compile_resources()
