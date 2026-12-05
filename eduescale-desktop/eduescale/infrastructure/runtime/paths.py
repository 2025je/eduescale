"""Resolve the per-user EduEscale data directory."""

import os
from pathlib import Path

_data_directory: Path | None = None
_cache_directory: Path | None = None


def application_data_directory() -> Path:
    if _data_directory is not None:
        return _data_directory
    return legacy_data_directory()


def application_cache_directory() -> Path:
    if _cache_directory is not None:
        return _cache_directory
    return application_data_directory()


def set_application_directories(data: Path, cache: Path) -> None:
    global _data_directory, _cache_directory
    _data_directory = data
    _cache_directory = cache


def legacy_data_directory() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base_directory = Path(local_app_data)
    else:
        base_directory = Path(
            os.environ.get(
                "XDG_STATE_HOME",
                str(Path.home() / ".local" / "state"),
            )
        )
    return base_directory / "EduEscale"
