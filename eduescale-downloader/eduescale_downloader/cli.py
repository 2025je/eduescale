"""Typer command-line options shared by the downloader and Desktop commands."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Annotated

import typer
from eduescale_contracts.schools import SchoolFilters
from pydantic import TypeAdapter


class LocationKind(str, Enum):
    REGIONS = "regions"
    PROVINCES = "provinces"
    DISTRICTS = "districts"


@dataclass(frozen=True)
class CommandOptions:
    output: Path | None
    locations: LocationKind | None
    complete_checkpoint: Path | None
    parent_code: str
    filters_json: str | None
    region_code: str
    province_code: str
    district_code: str
    management: str
    level: str
    checkpoint_dir: Path | None
    checkpoint_fingerprint: str | None


def build_app(handler: Callable[[CommandOptions], None]) -> typer.Typer:
    app = typer.Typer(
        add_completion=False,
        no_args_is_help=False,
        pretty_exceptions_enable=False,
        help="Descarga colegios del padrón ESCALE.",
    )

    @app.command()
    def command(
        output: Annotated[Path | None, typer.Option("--output")] = None,
        locations: Annotated[
            LocationKind | None,
            typer.Option(
                "--locations",
                metavar="TIPO",
                help="regions, provinces o districts",
            ),
        ] = None,
        complete_checkpoint: Annotated[
            Path | None, typer.Option("--complete-checkpoint")
        ] = None,
        parent_code: Annotated[str, typer.Option("--parent-code")] = "",
        filters_json: Annotated[str | None, typer.Option("--filters-json")] = None,
        region_code: Annotated[str, typer.Option("--region-code")] = "",
        province_code: Annotated[str, typer.Option("--province-code")] = "",
        district_code: Annotated[str, typer.Option("--district-code")] = "",
        management: Annotated[str, typer.Option("--management")] = "",
        level: Annotated[str, typer.Option("--level")] = "",
        checkpoint_dir: Annotated[Path | None, typer.Option("--checkpoint-dir")] = None,
        checkpoint_fingerprint: Annotated[
            str | None, typer.Option("--checkpoint-fingerprint")
        ] = None,
    ) -> None:
        if (
            sum(value is not None for value in (output, locations, complete_checkpoint))
            != 1
        ):
            raise typer.BadParameter(
                "Selecciona exactamente una operación: --output, --locations "
                "o --complete-checkpoint."
            )
        handler(
            CommandOptions(
                output=output,
                locations=locations,
                complete_checkpoint=complete_checkpoint,
                parent_code=parent_code,
                filters_json=filters_json,
                region_code=region_code,
                province_code=province_code,
                district_code=district_code,
                management=management,
                level=level,
                checkpoint_dir=checkpoint_dir,
                checkpoint_fingerprint=checkpoint_fingerprint,
            )
        )

    return app


def run_app(app: typer.Typer) -> None:
    try:
        app()
    except SystemExit as result:
        if result.code != 0:
            raise


def require_output(args: CommandOptions) -> Path:
    if args.output is None:
        raise typer.BadParameter("Se requiere --output para descargar colegios.")
    return args.output


def filters_from_args(args: CommandOptions) -> list[SchoolFilters]:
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
