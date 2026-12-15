import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

import httpx
from pydantic import BaseModel, Field
from tenacity import RetryCallState, Retrying, retry_if_exception, stop_after_attempt

from eduescale.application.errors import SearchCancelled
from eduescale.infrastructure.basemap.pmtiles import (
    USER_AGENT,
    RangeReader,
    plan_extract,
    write_extract,
)
from eduescale.infrastructure.http_retry import retry_after_seconds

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
ASSET_RETRIES = 3
LOGGER = logging.getLogger(__name__)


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


def _asset_retrying(cancelled: Callable[[], bool]) -> Retrying:
    def retry(error: BaseException) -> bool:
        if cancelled():
            raise SearchCancelled
        if isinstance(error, httpx.TransportError):
            return True
        return isinstance(error, httpx.HTTPStatusError) and (
            error.response.status_code == 429
            or 500 <= error.response.status_code <= 599
        )

    def before_sleep(state: RetryCallState) -> None:
        assert state.outcome is not None
        error = state.outcome.exception()
        assert isinstance(error, httpx.HTTPError)
        delay = min(0.5 * (2 ** (state.attempt_number - 1)), 8.0)
        if isinstance(error, httpx.HTTPStatusError):
            try:
                server_delay = retry_after_seconds(
                    error.response.headers.get("Retry-After", ""), 30.0
                )
            except ValueError:
                LOGGER.warning("Invalid Retry-After header for basemap asset download.")
            else:
                if server_delay is not None:
                    delay = max(delay, server_delay)
        LOGGER.warning(
            "Error al descargar recurso del mapa: %s. Reintentando (%d/%d)...",
            error,
            state.attempt_number,
            ASSET_RETRIES,
        )
        while delay > 0:
            if cancelled():
                raise SearchCancelled
            interval = min(delay, 0.1)
            time.sleep(interval)
            delay -= interval
        if cancelled():
            raise SearchCancelled

    return Retrying(
        stop=stop_after_attempt(ASSET_RETRIES + 1),
        retry=retry_if_exception(retry),
        before_sleep=before_sleep,
        reraise=True,
    )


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
            for attempt in _asset_retrying(cancelled):
                with attempt:
                    if cancelled():
                        raise SearchCancelled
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
