import subprocess

from eduescale_contracts.locations import LocationList
from pydantic import ValidationError

from eduescale.application.errors import LocationFetchError
from eduescale.infrastructure.runtime.downloader_process import run_downloader


class ESCALELocationProvider:
    def fetch(self, kind: str, parent_code: str) -> list[tuple[str, str]]:
        if kind not in {"regions", "provinces", "districts"}:
            raise ValueError(f"Tipo de ubicación desconocido: {kind}")
        try:
            result = run_downloader(["--locations", kind, "--parent-code", parent_code])
        except (OSError, UnicodeError, subprocess.TimeoutExpired) as error:
            raise LocationFetchError(str(error)) from error
        if result.returncode:
            raise LocationFetchError(
                result.stderr.strip() or "No se pudieron consultar las ubicaciones."
            )
        try:
            return LocationList.model_validate_json(result.stdout).root
        except ValidationError as error:
            raise LocationFetchError(
                "El descargador devolvió ubicaciones no válidas."
            ) from error
