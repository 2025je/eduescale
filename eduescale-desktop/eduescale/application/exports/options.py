from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from eduescale_contracts.eduescale.origin import BaseDistrict


@dataclass(frozen=True)
class ExportOptions:
    origin: BaseDistrict
    distance: Literal["straight", "road"]
    transport: Literal["auto", "pedestrian"]
    road_graph: Path | None = None
