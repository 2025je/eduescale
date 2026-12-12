import filecmp
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths

from eduescale.infrastructure.persistence.checkpoints import checkpoint_id_for_path
from eduescale.infrastructure.runtime.paths import legacy_data_directory

MIGRATION_MARKER = ".legacy-migration-complete"


def _standard_directory(location: QStandardPaths.StandardLocation) -> Path:
    directory = QStandardPaths.writableLocation(location)
    if not directory:
        raise OSError(f"Qt no proporcionó una ubicación para {location.name}.")
    return Path(directory)


def _copy_file(source: Path, destination: Path) -> None:
    if source.is_symlink() or destination.is_symlink():
        raise OSError(f"No se pueden migrar enlaces simbólicos: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=".eduescale-migration-", dir=destination.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
        if source.suffix.lower() == ".sqlite3":
            with (
                closing(
                    sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
                ) as db,
                closing(sqlite3.connect(temporary_path)) as snapshot,
            ):
                db.backup(snapshot)
            shutil.copystat(source, temporary_path)
        else:
            shutil.copy2(source, temporary_path)
        if destination.exists():
            if not destination.is_file() or not filecmp.cmp(
                temporary_path, destination, shallow=False
            ):
                raise FileExistsError(
                    f"El archivo de destino ya existe y es diferente: {destination}"
                )
        else:
            os.link(temporary_path, destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _copy_tree(source: Path, destination: Path) -> None:
    if source.is_symlink() or destination.is_symlink():
        raise OSError(f"No se pueden migrar enlaces simbólicos: {source}")
    if source.is_dir():
        destination.mkdir(parents=True, exist_ok=True)
        for child in source.iterdir():
            if child.name.endswith(
                (".sqlite3-wal", ".sqlite3-shm", ".sqlite3-journal")
            ):
                database = child.with_name(child.name.rsplit("-", 1)[0])
                if database.is_file():
                    continue
            _copy_tree(child, destination / child.name)
    elif source.is_file():
        _copy_file(source, destination)
    else:
        raise OSError(f"No se puede migrar este archivo: {source}")


def migrate_legacy_data(
    legacy: Path, data: Path, cache: Path, settings: QSettings
) -> None:
    marker = data / MIGRATION_MARKER
    if marker.is_symlink() or data.is_symlink() or cache.is_symlink():
        raise OSError("Las carpetas de destino no pueden ser enlaces simbólicos.")
    if marker.is_file():
        return
    if (
        legacy.resolve() == data.resolve()
        or legacy.resolve() in data.resolve().parents
        or data.resolve() in legacy.resolve().parents
        or cache.resolve() == legacy.resolve()
        or legacy.resolve() in cache.resolve().parents
    ):
        raise OSError(
            "La carpeta de destino coincide con la carpeta de datos anterior."
        )

    if legacy.exists():
        if not legacy.is_dir() or legacy.is_symlink():
            raise OSError(f"La carpeta de datos anterior no es válida: {legacy}")
        for child in legacy.iterdir():
            destination = (
                cache / child.name
                if child.name in {"basemap", "routing"}
                else data / child.name
            )
            _copy_tree(child, destination)

        old_paths = {legacy / "escale.sqlite3"}
        old_paths.update(
            path
            for path in legacy.rglob("*")
            if path.is_file() and path.suffix.lower() == ".sqlite3"
        )
        selected_destination = None
        selected = settings.value("data/offlineDatabasePath")
        if isinstance(selected, str) and selected:
            old_path = Path(selected)
            try:
                relative = old_path.relative_to(legacy)
            except ValueError:
                pass
            else:
                new_path = data / relative
                if old_path.is_file() and new_path.is_file():
                    old_paths.add(old_path)
                    selected_destination = new_path
        for old_path in old_paths:
            relative = old_path.relative_to(legacy)
            old_checkpoint = (
                data / "download-checkpoints" / checkpoint_id_for_path(old_path)
            )
            if old_checkpoint.is_dir():
                new_checkpoint = (
                    data
                    / "download-checkpoints"
                    / checkpoint_id_for_path(data / relative)
                )
                _copy_tree(old_checkpoint, new_checkpoint)
        if selected_destination is not None:
            settings.setValue("data/offlineDatabasePath", str(selected_destination))
            settings.sync()
            if settings.status() != QSettings.Status.NoError:
                raise OSError("No se pudo guardar la nueva ruta de la base offline.")

    data.mkdir(parents=True, exist_ok=True)
    marker.touch(exist_ok=True)


def standard_directories() -> tuple[Path, Path]:
    return (
        _standard_directory(QStandardPaths.StandardLocation.AppLocalDataLocation),
        _standard_directory(QStandardPaths.StandardLocation.CacheLocation),
    )


def prepare_standard_paths(settings: QSettings) -> tuple[Path, Path]:
    data, cache = standard_directories()
    migrate_legacy_data(legacy_data_directory(), data, cache, settings)
    return data, cache
