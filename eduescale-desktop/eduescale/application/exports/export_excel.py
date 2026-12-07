from pathlib import Path

from eduescale.application.ports import ExportGateway


class ExportExcel:
    def __init__(self, gateway: ExportGateway):
        self._gateway = gateway

    def execute(
        self,
        database_path: Path,
        output_path: Path,
        include_google_maps: bool = False,
        *,
        password: str | None = None,
        compressed: bool = False,
    ) -> None:
        self._gateway.export(
            "excel",
            database_path,
            output_path,
            password,
            compressed,
            include_google_maps,
        )
