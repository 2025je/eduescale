import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from eduescale_contracts.schools import SchoolFilters

from eduescale.infrastructure.runtime.downloader_process import run_downloader
from eduescale.infrastructure.runtime.paths import application_data_directory


def checkpoint_id_for_path(output_path: Path) -> str:
    target_identity = str(output_path.resolve()).casefold()
    return hashlib.sha256(target_identity.encode("utf-8")).hexdigest()[:20]


class DownloadCheckpointGateway:
    def prepare(
        self,
        output_path: Path,
        filters: list[SchoolFilters],
    ) -> tuple[Path, str]:
        target_mtime = output_path.stat().st_mtime_ns if output_path.exists() else None
        fingerprint_payload = json.dumps(
            {
                "filters": [item.model_dump(mode="json") for item in filters],
                "target_mtime_ns": target_mtime,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        fingerprint = hashlib.sha256(fingerprint_payload.encode("utf-8")).hexdigest()
        checkpoint_directory = (
            application_data_directory()
            / "download-checkpoints"
            / checkpoint_id_for_path(output_path)
        )
        return checkpoint_directory, fingerprint

    def complete(self, checkpoint_directory: Path) -> str | None:
        try:
            result = run_downloader(
                ["--complete-checkpoint", str(checkpoint_directory)], timeout=15
            )
        except (OSError, UnicodeError, subprocess.TimeoutExpired) as error:
            return str(error)
        if result.returncode:
            return result.stderr.strip() or "No se pudo completar el checkpoint."
        try:
            shutil.rmtree(checkpoint_directory)
        except FileNotFoundError:
            pass
        except OSError as error:
            return str(error)
        return None
