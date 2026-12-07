import ast
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[1]


def _forbidden_imports(path: Path, forbidden: tuple[str, ...]) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    violations = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules = [node.module] + [
                f"{node.module}.{alias.name}" for alias in node.names
            ]
        else:
            continue
        violations.extend(
            module
            for module in modules
            if any(
                module == prefix or module.startswith(prefix + ".")
                for prefix in forbidden
            )
        )
    return violations


def test_project_import_boundaries():
    projects = {
        REPOSITORY / "eduescale-desktop" / "eduescale": (
            "eduescale_downloader.infrastructure",
            "eduescale_downloader.worker",
        ),
        REPOSITORY / "eduescale-downloader" / "eduescale_downloader": ("eduescale",),
        REPOSITORY / "eduescale-contracts" / "python" / "eduescale_contracts": (
            "eduescale",
            "eduescale_downloader",
            "PySide6",
            "sqlalchemy",
            "httpx",
        ),
    }
    violations = []
    for root, forbidden in projects.items():
        assert root.is_dir(), f"Missing project source directory: {root}"
        for path in root.rglob("*.py"):
            violations.extend(
                f"{path.relative_to(REPOSITORY)}: {module}"
                for module in _forbidden_imports(path, forbidden)
            )
    assert not violations, "\n".join(violations)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import eduescale_downloader.infrastructure.escale", True),
        ("from eduescale_downloader import worker", True),
        ("from eduescale_downloader.infrastructure import escale", True),
        ("from eduescale_downloader.api import download_snapshot", False),
        ("import eduescale_downloader.worker_extra", False),
    ],
)
def test_boundary_check_handles_import_forms(tmp_path, source, expected):
    source_file = tmp_path / "example.py"
    source_file.write_text(source, encoding="utf-8")
    forbidden = ("eduescale_downloader.infrastructure", "eduescale_downloader.worker")
    assert bool(_forbidden_imports(source_file, forbidden)) is expected
