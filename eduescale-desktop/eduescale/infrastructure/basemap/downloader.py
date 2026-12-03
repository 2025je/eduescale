import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

import httpx
from pydantic import BaseModel, Field

from eduescale.application.errors import SearchCancelled
from eduescale.infrastructure.basemap.pmtiles import (
    USER_AGENT,
    RangeReader,
    plan_extract,
    write_extract,
)

BUILDS_URL = "https://build.protomaps.com"
ASSETS_URL = "https://protomaps.github.io/basemaps-assets"
FLAVORS = ("light", "dark", "grayscale")
FONTS = ("Noto Sans Regular", "Noto Sans Medium", "Noto Sans Italic")
GLYPH_RANGES = ("0-255", "256-511", "8192-8447")
SPRITE_SUFFIXES = (".json", ".png", "@2x.json", "@2x.png")
PERU_BOUNDS = (-81.4, -18.4, -68.6, 0.1)
DEFAULT_MAX_ZOOM = 10
MIN_MAX_ZOOM = 4
MAX_MAX_ZOOM = 14
BUILD_LOOKBACK_DAYS = 14


class BasemapManifest(BaseModel):
    max_zoom: int = Field(ge=MIN_MAX_ZOOM, le=MAX_MAX_ZOOM)


@dataclass(frozen=True)
class BasemapFiles:
    directory: Path

    @property
    def pmtiles(self) -> Path:
        return self.directory / "peru.pmtiles"

    @property
    def manifest(self) -> Path:
        return self.directory / "basemap.json"

    def is_complete(self) -> bool:
        return self.manifest.is_file() and self.pmtiles.is_file()

    def max_zoom(self) -> int:
        try:
            return BasemapManifest.model_validate_json(
                self.manifest.read_bytes()
            ).max_zoom
        except (OSError, ValueError):
            return 0


def latest_build_url(today: date | None = None) -> str:
    today = today or date.today()
    for days in range(BUILD_LOOKBACK_DAYS):
        url = f"{BUILDS_URL}/{(today - timedelta(days=days)):%Y%m%d}.pmtiles"
        try:
            response = httpx.head(
                url,
                headers={"User-Agent": USER_AGENT},
                timeout=30,
                follow_redirects=True,
            )
        except httpx.HTTPError:
            continue
        if response.status_code == 200:
            return url
    raise ValueError("No se encontró una compilación reciente del mapa de Protomaps.")


def _asset_paths() -> list[str]:
    paths = [
        f"fonts/{font}/{glyph_range}.pbf"
        for font in FONTS
        for glyph_range in GLYPH_RANGES
    ]
    paths += [
        f"sprites/v4/{flavor}{suffix}"
        for flavor in FLAVORS
        for suffix in SPRITE_SUFFIXES
    ]
    return paths


def _download_assets(files: BasemapFiles, cancelled: Callable[[], bool]) -> None:
    with httpx.Client(
        headers={"User-Agent": USER_AGENT}, timeout=60, follow_redirects=True
    ) as client:
        for relative in _asset_paths():
            if cancelled():
                raise SearchCancelled
            target = files.directory / relative
            if target.is_file():
                continue
            response = client.get(f"{ASSETS_URL}/{quote(relative)}")
            response.raise_for_status()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(response.content)


def download_basemap(
    files: BasemapFiles,
    cancelled: Callable[[], bool],
    progress: Callable[[int, int], None],
    *,
    max_zoom: int = DEFAULT_MAX_ZOOM,
    build_url: str | None = None,
    bounds: tuple[float, float, float, float] = PERU_BOUNDS,
) -> None:
    max_zoom = min(max(max_zoom, MIN_MAX_ZOOM), MAX_MAX_ZOOM)
    files.manifest.unlink(missing_ok=True)
    files.directory.mkdir(parents=True, exist_ok=True)
    _download_assets(files, cancelled)
    reader = RangeReader(build_url or latest_build_url())
    plan = plan_extract(reader, bounds, max_zoom, cancelled)
    write_extract(reader, plan, files.pmtiles, bounds, max_zoom, cancelled, progress)
    files.manifest.write_text(json.dumps({"max_zoom": max_zoom}), encoding="utf-8")
