from pathlib import Path

from eduescale.application.exports.options import ExportOptions
from eduescale.application.ports import ExportGateway


class ExportEduEscale:
    def __init__(self, gateway: ExportGateway):
        self._gateway = gateway

    def execute(
        self,
        database_path: Path,
        output_path: Path,
        password: str | None = None,
        compressed: bool = False,
        *,
        include_google_maps: bool = False,
        options: ExportOptions | None = None,
    ) -> None:
        self._gateway.export(
            "eduescale",
            database_path,
            output_path,
            password,
            compressed,
            include_google_maps,
            **({"options": options} if options is not None else {}),
        )
