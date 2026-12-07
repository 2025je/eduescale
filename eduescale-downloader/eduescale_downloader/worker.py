import argparse
import logging
import sys
from pathlib import Path

from eduescale_contracts.events import (
    EVENT_MARKER,
    CompletedEvent,
    FailedEvent,
    encode_event,
)
from eduescale_contracts.locations import LocationList
from eduescale_contracts.schools import SchoolFilters
from eduescale_contracts.snapshot import SNAPSHOT_EXTENSION
from pydantic import TypeAdapter

from eduescale_downloader.infrastructure.escale.client import (
    fetch_districts,
    fetch_provinces,
    fetch_regions,
)
from eduescale_downloader.infrastructure.escale.school_fetcher import SchoolFetcher
from eduescale_downloader.infrastructure.persistence.checkpoints import (
    DownloadCheckpoint,
)

LOGGER = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Descarga colegios del padrón ESCALE.")
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--output", type=Path)
    operation.add_argument("--locations", choices=("regions", "provinces", "districts"))
    operation.add_argument("--complete-checkpoint", type=Path)
    parser.add_argument("--parent-code", default="")
    parser.add_argument("--filters-json")
    parser.add_argument("--region-code", default="")
    parser.add_argument("--province-code", default="")
    parser.add_argument("--district-code", default="")
    parser.add_argument("--management", default="")
    parser.add_argument("--level", default="")
    parser.add_argument("--checkpoint-dir", type=Path)
    parser.add_argument("--checkpoint-fingerprint")
    return parser


def filters_from_args(args: argparse.Namespace) -> list[SchoolFilters]:
    if args.filters_json is not None:
        return TypeAdapter(list[SchoolFilters]).validate_json(args.filters_json)
    return [
        SchoolFilters.model_validate(
            {
                "region_code": args.region_code,
                "province_code": args.province_code,
                "district_code": args.district_code,
                "management": args.management,
                "level": args.level,
            }
        )
    ]


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = build_parser()
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if args.locations:
        if args.locations == "regions":
            locations = fetch_regions()
        elif args.locations == "provinces":
            locations = fetch_provinces(args.parent_code)
        else:
            locations = fetch_districts(args.parent_code)
        print(LocationList(locations).model_dump_json())
        return
    if args.complete_checkpoint is not None:
        DownloadCheckpoint.mark_directory_complete(args.complete_checkpoint)
        return
    if args.output is None:
        parser.error("Se requiere --output para descargar colegios.")
    if args.output.suffix.lower() != SNAPSHOT_EXTENSION:
        parser.error(
            f"La salida del descargador debe tener extensión {SNAPSHOT_EXTENSION}."
        )
    try:
        SchoolFetcher(
            args.output,
            filters_from_args(args),
            checkpoint_dir=args.checkpoint_dir,
            checkpoint_fingerprint=args.checkpoint_fingerprint,
        ).run()
    except Exception as error:
        LOGGER.error(
            "%s%s", EVENT_MARKER, encode_event(FailedEvent(message=str(error)))
        )
        raise
    LOGGER.info("%s%s", EVENT_MARKER, encode_event(CompletedEvent()))


if __name__ == "__main__":
    main()
