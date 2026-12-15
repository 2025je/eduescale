from pathlib import Path

from eduescale.application.exports.export_eduescale import ExportEduEscale
from eduescale.application.exports.export_excel import ExportExcel
from eduescale.application.exports.export_pdf import ExportPdf
from eduescale.application.exports.options import ExportOptions
from eduescale.application.ports import ExportGateway, ExportType


class ExportData:
    def __init__(
        self,
        gateway: ExportGateway,
        *,
        excel: ExportExcel | None = None,
        pdf: ExportPdf | None = None,
        eduescale: ExportEduEscale | None = None,
    ):
        self._excel = excel if excel is not None else ExportExcel(gateway)
        self._pdf = pdf if pdf is not None else ExportPdf(gateway)
        self._eduescale = (
            eduescale if eduescale is not None else ExportEduEscale(gateway)
        )

    def execute(
        self,
        export_type: ExportType,
        database_path: Path,
        output_path: Path,
        password: str | None = None,
        compressed: bool = False,
        include_google_maps: bool = False,
        options: ExportOptions | None = None,
    ) -> None:
        if export_type == "excel":
            self._excel.execute(
                database_path,
                output_path,
                include_google_maps,
                password=password,
                compressed=compressed,
                **({"options": options} if options is not None else {}),
            )
        elif export_type == "pdf":
            self._pdf.execute(
                database_path,
                output_path,
                include_google_maps,
                password=password,
                compressed=compressed,
                **({"options": options} if options is not None else {}),
            )
        elif export_type == "eduescale":
            self._eduescale.execute(
                database_path,
                output_path,
                password,
                compressed,
                include_google_maps=include_google_maps,
                **({"options": options} if options is not None else {}),
            )
        else:
            raise ValueError(f"Formato de exportación desconocido: {export_type}")
