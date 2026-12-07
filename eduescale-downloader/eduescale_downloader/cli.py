"""Argument parsing shared by the downloader and Desktop commands."""

import argparse
from pathlib import Path

from eduescale_contracts.schools import SchoolFilters
from pydantic import TypeAdapter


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
