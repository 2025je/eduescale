import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from packaging.requirements import Requirement
from PySide6.QtCore import QFile, QIODevice, QResource

from eduescale.gui.adapters.about import load_about_info
from scripts.maintenance import compile_resources, generate_third_party
from scripts.maintenance.generate_third_party import build_notices

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def test_generated_notices_are_embedded_in_resources(tmp_path, monkeypatch):
    notices = build_notices()
    notices["components"].append(
        {
            "name": "new-dependency",
            "version": "1.2.3",
            "license": "MIT",
            "category": "Python",
            "direct": True,
            "url": "",
        }
    )
    monkeypatch.setattr(compile_resources, "build_notices", lambda: notices)
    output = tmp_path / "resources.rcc"
    compile_resources.compile_resources(output)

    root = "/test-generated-notices"
    assert QResource.registerResource(str(output), root)
    try:
        resource = QFile(f":{root}/eduescale/gui/assets/legal/third_party.json")
        assert resource.open(QIODevice.OpenModeFlag.ReadOnly)
        assert json.loads(bytes(resource.readAll())) == notices
        resource.close()
        del resource
    finally:
        assert QResource.unregisterResource(str(output), root)


def test_missing_required_dependency_fails_generation(monkeypatch):
    monkeypatch.setattr(
        generate_third_party.metadata,
        "distribution",
        Mock(side_effect=generate_third_party.metadata.PackageNotFoundError("missing")),
    )

    with pytest.raises(
        RuntimeError, match="Required dependency missing is not installed"
    ):
        generate_third_party._python_components([Requirement("missing")], "Desktop")


def test_required_extra_dependencies_are_included(monkeypatch):
    parent = Mock()
    parent.requires = ['child; extra == "enabled"', 'optional; extra == "other"']
    parent.metadata = {"Name": "parent"}
    parent.version = "1"
    child = Mock()
    child.requires = []
    child.metadata = {"Name": "child"}
    child.version = "2"
    monkeypatch.setattr(
        generate_third_party.metadata,
        "distribution",
        lambda name: {"parent": parent, "child": child}[name],
    )
    monkeypatch.setattr(generate_third_party, "_license_of", lambda metadata: "MIT")
    monkeypatch.setattr(generate_third_party, "_homepage_of", lambda metadata: "")

    components = generate_third_party._python_components(
        [Requirement("parent"), Requirement("parent[enabled]")], "Desktop"
    )
    assert {component["name"] for component in components} == {"parent", "child"}


def test_python_notices_group_dependencies_by_project():
    components = build_notices()["components"]
    groups = {
        category: {
            generate_third_party._normalize_name(component["name"]): component["direct"]
            for component in components
            if component["category"] == category
        }
        for category in (
            "Desktop · Python",
            "Downloader · Python",
            "Contracts · Python",
        )
    }

    assert groups["Desktop · Python"]["pyside6-essentials"] is True
    assert groups["Desktop · Python"]["tenacity"] is True
    assert groups["Downloader · Python"]["tenacity"] is True
    assert groups["Downloader · Python"]["pydantic-xml"] is True
    assert groups["Downloader · Python"]["typer"] is True
    assert groups["Downloader · Python"]["rich"] is False
    assert groups["Contracts · Python"]["pydantic"] is True
    assert groups["Contracts · Python"]["cryptography"] is True
    assert "pyside6-essentials" not in groups["Contracts · Python"]


def test_notices_exclude_first_party_packages():
    names = {component["name"] for component in build_notices()["components"]}
    assert "eduescale-contracts" not in names
    assert "eduescale-downloader" not in names


def test_bundled_license_matches_repository_license():
    bundled = PROJECT_ROOT / "eduescale" / "gui" / "assets" / "legal" / "LICENSE.txt"

    assert bundled.read_bytes() == (PROJECT_ROOT.parent / "LICENSE").read_bytes()


def test_about_info_reads_bundled_resources():
    info = load_about_info()

    assert info["application"]["license"] == "MIT"
    assert "Permission is hereby granted" in info["application"]["licenseText"]
    names = {component["name"] for component in info["components"]}
    assert {"maplibre-gl", "Roboto"} <= names
    assert any(name.lower().startswith("pyside6") for name in names)
    districts = info["geographicSources"]["districts"]
    assert districts["provider"] == "INEI"
    assert districts["source_date"] is None
    assert "Ley 31644 (2022)" in districts["derived_boundaries"]
    assert info["geographicSources"]["plazas"]["provider"].startswith("OpenStreetMap")
