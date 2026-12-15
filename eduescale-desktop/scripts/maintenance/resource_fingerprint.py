import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree

PROJECT_ROOT = Path(__file__).resolve().parents[2]
GUI = Path("eduescale") / "gui"
FINGERPRINT = GUI / "resources.build.json"
RESOURCE = GUI / "resources.rcc"


def input_files(root: Path) -> set[Path]:
    manifest = root / GUI / "resources.qrc"
    files = {
        GUI / "resources.qrc",
        Path("package.json"),
        Path("package-lock.json"),
        Path("pyproject.toml"),
        Path("uv.lock"),
    }
    files.update(
        p.relative_to(root) for p in (root / GUI / "qml").rglob("*") if p.is_file()
    )
    for folder in ("scripts/geo", "scripts/maplibre", "scripts/maintenance"):
        files.update(
            p.relative_to(root)
            for p in (root / folder).rglob("*")
            if p.is_file() and p.suffix in (".py", ".mjs")
        )
    files.update(
        p.relative_to(root)
        for p in (root / GUI / "assets" / "maplibre" / "src").rglob("*.ts")
    )
    for item in ElementTree.parse(manifest).iter("file"):
        alias = item.get("alias", "")
        if (
            alias == "assets/legal/third_party.json"
            or alias.startswith("assets/maplibre/generated/")
            or alias == "assets/maplibre/vendor/turf/eduescale-geo.js"
        ):
            continue
        if item.text is None:
            raise ValueError("Recurso Qt sin ruta.")
        files.add(GUI / item.text)
    return files


def snapshot(root: Path) -> dict[str, str]:
    return {
        path.as_posix(): hashlib.sha256((root / path).read_bytes()).hexdigest()
        for path in sorted(input_files(root) | {RESOURCE})
    }


def write_fingerprint(root: Path) -> None:
    (root / FINGERPRINT).write_text(
        json.dumps(snapshot(root), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def stale_reason(root: Path) -> str | None:
    try:
        stored = json.loads((root / FINGERPRINT).read_text(encoding="utf-8"))
        current = snapshot(root)
    except (OSError, ValueError, ElementTree.ParseError) as error:
        return f"no se pudo verificar la huella ({error})"
    if stored != current:
        return "los recursos o sus fuentes han cambiado"
    return None
