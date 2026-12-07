"""Comando para descargar y exportar desde Desktop."""

import logging
import tempfile
import time
from pathlib import Path

from eduescale_contracts.snapshot import SNAPSHOT_EXTENSION
from eduescale_downloader.api import download_snapshot
from eduescale_downloader.cli import build_parser, filters_from_args

from eduescale.infrastructure.persistence.snapshot_import import import_snapshot


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.output is None:
        parser.error("Se requiere --output para descargar colegios.")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(
        prefix=".eduescale-download-", dir=args.output.parent
    ) as directory:
        snapshot = Path(directory) / f"colegios{SNAPSHOT_EXTENSION}"
        download_snapshot(
            snapshot,
            filters_from_args(args),
            checkpoint_dir=args.checkpoint_dir,
            checkpoint_fingerprint=args.checkpoint_fingerprint,
        )
        import_snapshot(snapshot, args.output, lambda: False, started_monotonic=started)


if __name__ == "__main__":
    main()
