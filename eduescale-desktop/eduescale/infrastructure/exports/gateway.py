from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType

from eduescale.application.exports.options import ExportOptions
from eduescale.application.ports import ExportType

ExportHandler = Callable[
    [Path, Path, str | None, bool, bool, ExportOptions | None], None
]


def _export_excel(
    database_path: Path,
    output_path: Path,
    password: str | None,
    compressed: bool,
    include_google_maps: bool,
    options: ExportOptions | None,
) -> None:
    from eduescale.infrastructure.exports.excel import export_excel

    _ = password, compressed
    export_excel(database_path, output_path, include_google_maps, options=options)


def _export_eduescale(
    database_path: Path,
    output_path: Path,
    password: str | None,
    compressed: bool,
    include_google_maps: bool,
    options: ExportOptions | None,
) -> None:
    from eduescale.infrastructure.exports.eduescale import export_eduescale

    _ = include_google_maps
    export_eduescale(
        database_path,
        output_path,
        password,
        compressed=compressed,
        origin=options.origin if options else None,
    )


def _export_pdf(
    database_path: Path,
    output_path: Path,
    password: str | None,
    compressed: bool,
    include_google_maps: bool,
    options: ExportOptions | None,
) -> None:
    from eduescale.infrastructure.exports.pdf import export_pdf

    _ = password, compressed
    export_pdf(database_path, output_path, include_google_maps, options=options)


EXPORT_HANDLERS: Mapping[ExportType, ExportHandler] = MappingProxyType(
    {
        "excel": _export_excel,
        "eduescale": _export_eduescale,
        "pdf": _export_pdf,
    }
)


class FilesystemExportGateway:
    def export(
        self,
        export_type: ExportType,
        database_path: Path,
        output_path: Path,
        password: str | None = None,
        compressed: bool = False,
        include_google_maps: bool = False,
        options: ExportOptions | None = None,
    ) -> None:
        handler = EXPORT_HANDLERS.get(export_type)
        if handler is None:
            raise ValueError(f"Formato de exportación desconocido: {export_type}")
        handler(
            database_path,
            output_path,
            password,
            compressed,
            include_google_maps,
            options,
        )
