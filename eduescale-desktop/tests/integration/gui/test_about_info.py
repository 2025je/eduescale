import sys
from pathlib import Path

import pytest

from eduescale.gui.adapters.about import load_about_info
from scripts.maintenance.generate_third_party import build_notices, render

PROJECT_ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.skipif(
    sys.version_info[:2] != (3, 14),
    reason="Notices are generated from the Python 3.14 Windows build environment",
)
def test_committed_notices_match_installed_dependencies():
    committed = (
        PROJECT_ROOT / "eduescale" / "gui" / "assets" / "legal" / "third_party.json"
    ).read_text(encoding="utf-8")

    assert committed == render(build_notices()), (
        "Run `uv run python scripts/maintenance/generate_third_party.py` to refresh the notices."
    )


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
