"""Comando para descargar y exportar desde Desktop."""

import logging
import tempfile
import time
from pathlib import Path

from eduescale_contracts.snapshot import SNAPSHOT_EXTENSION
from eduescale_downloader.api import download_snapshot
from eduescale_downloader.cli import (
    CommandOptions,
    build_app,
    filters_from_args,
    require_output,
    run_app,
)

from eduescale.infrastructure.persistence.snapshot_import import import_snapshot


def _run(args: CommandOptions) -> None:
    output = require_output(args)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    output.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(
        prefix=".eduescale-download-", dir=output.parent
    ) as directory:
        snapshot = Path(directory) / f"colegios{SNAPSHOT_EXTENSION}"
        download_snapshot(
            snapshot,
            filters_from_args(args),
            checkpoint_dir=args.checkpoint_dir,
            checkpoint_fingerprint=args.checkpoint_fingerprint,
        )
        import_snapshot(snapshot, output, lambda: False, started_monotonic=started)


app = build_app(_run)


def main() -> None:
    run_app(app)


if __name__ == "__main__":
    main()
