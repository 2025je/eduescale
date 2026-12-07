import logging
import sys

import typer
from eduescale_contracts.events import (
    EVENT_MARKER,
    CompletedEvent,
    FailedEvent,
    encode_event,
)
from eduescale_contracts.locations import LocationList
from eduescale_contracts.snapshot import SNAPSHOT_EXTENSION

from eduescale_downloader.api import download_snapshot
from eduescale_downloader.cli import (
    CommandOptions,
    LocationKind,
    build_app,
    filters_from_args,
    require_output,
    run_app,
)
from eduescale_downloader.infrastructure.escale.client import (
    fetch_districts,
    fetch_provinces,
    fetch_regions,
)
from eduescale_downloader.infrastructure.persistence.checkpoints import (
    DownloadCheckpoint,
)

LOGGER = logging.getLogger(__name__)


def _run(args: CommandOptions) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if args.locations:
        if args.locations == LocationKind.REGIONS:
            locations = fetch_regions()
        elif args.locations == LocationKind.PROVINCES:
            locations = fetch_provinces(args.parent_code)
        else:
            locations = fetch_districts(args.parent_code)
        print(LocationList(locations).model_dump_json())
        return
    if args.complete_checkpoint is not None:
        DownloadCheckpoint.mark_directory_complete(args.complete_checkpoint)
        return
    output = require_output(args)
    if output.suffix.lower() != SNAPSHOT_EXTENSION:
        raise typer.BadParameter(
            f"La salida del descargador debe tener extensión {SNAPSHOT_EXTENSION}."
        )
    try:
        download_snapshot(
            output,
            filters_from_args(args),
            checkpoint_dir=args.checkpoint_dir,
            checkpoint_fingerprint=args.checkpoint_fingerprint,
        )
    except Exception as error:
        LOGGER.error(
            "%s%s", EVENT_MARKER, encode_event(FailedEvent(message=str(error)))
        )
        raise
    LOGGER.info("%s%s", EVENT_MARKER, encode_event(CompletedEvent()))


app = build_app(_run)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="backslashreplace")
    run_app(app)


if __name__ == "__main__":
    main()
