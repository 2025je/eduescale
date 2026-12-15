import json
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime
from html import escape
from itertools import chain
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRect, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QTextDocument,
)

from eduescale.application.exports.options import ExportOptions
from eduescale.infrastructure.exports.distances import DISTANCE_HEADERS, distance_rows
from eduescale.infrastructure.exports.excel import (
    EXCEL_FIELDS,
    EXCEL_LEVEL_LABELS,
    GOOGLE_MAPS_HEADER,
    HEADERS,
    LEVEL_ORDER_SQL,
    MANAGEMENT_LABELS,
    MANAGEMENT_ORDER_SQL,
    MULTILEVEL_HEADERS,
    google_maps_url,
    management_group,
    multilevel_values,
)
from eduescale.infrastructure.exports.multilevel import multi_level_schools

PAGE_RESOLUTION = 120
PAGE_MARGIN_MM = 5
FOOTER_HEIGHT = 18
CELL_PADDING = 5
COLUMN_WIDTH_RATIOS = (0.35, 1.4, 1.8, 1.0, 0.65, 0.7, 0.55, 0.65)
WRAP_FLAGS = int(Qt.TextFlag.TextWrapAnywhere)
CELL_FLAGS = (
    int(Qt.AlignmentFlag.AlignLeft) | int(Qt.AlignmentFlag.AlignVCenter) | WRAP_FLAGS
)
HEADER_FLAGS = (
    int(Qt.AlignmentFlag.AlignHCenter) | int(Qt.AlignmentFlag.AlignVCenter) | WRAP_FLAGS
)


class _PdfRenderer:
    def __init__(
        self, writer: QPdfWriter, painter: QPainter, include_google_maps: bool = False
    ):
        self.writer = writer
        self.painter = painter
        self.headers = (
            HEADERS + (GOOGLE_MAPS_HEADER,) if include_google_maps else HEADERS
        )
        # QPdfWriter's painter starts at the printable area's origin.
        self.page_rect = QRect(0, 0, writer.width(), writer.height())
        self.content_bottom = (
            self.page_rect.y() + self.page_rect.height() - FOOTER_HEIGHT
        )
        self.y = self.page_rect.y()
        self.page_number = 1
        self.page_has_content = False
        self.current_heading: tuple[str, str] | None = None
        self.current_district: tuple[str, str, str] | None = None
        self.last_district: tuple[str, str, str] | None = None
        self.district_colors: dict[tuple[str, str, str], QColor] = {}
        self.table_color = QColor("#1E4D73")
        self.row_index = 0
        self.title_font = QFont("Sans Serif")
        self.title_font.setPointSizeF(8.5)
        self.title_font.setBold(True)
        self.region_title_font = QFont("Sans Serif")
        self.region_title_font.setPointSizeF(14)
        self.region_title_font.setBold(True)
        self.province_title_font = QFont("Sans Serif")
        self.province_title_font.setPointSizeF(11)
        self.province_title_font.setBold(True)
        self.district_title_font = QFont("Sans Serif")
        self.district_title_font.setPointSizeF(9.5)
        self.district_title_font.setBold(True)
        self.summary_title_font = QFont("Sans Serif")
        self.summary_title_font.setPointSizeF(14)
        self.summary_title_font.setBold(True)
        self.summary_font = QFont("Sans Serif")
        self.summary_font.setPointSizeF(9)
        self.header_font = QFont("Sans Serif")
        self.header_font.setPointSizeF(7.5)
        self.header_font.setBold(True)
        self.body_font = QFont("Sans Serif")
        self.body_font.setPointSizeF(8)
        self.footer_font = QFont("Sans Serif")
        self.footer_font.setPointSizeF(7)
        self.widths = self._column_widths()

    def draw_summary(
        self,
        generated_at: str,
        school_count: int,
        region_count: int,
        province_count: int,
        district_count: int,
        level_counts: dict[str, int],
    ):
        full_width = (sum(self.widths),)
        self._draw_row(
            ("Resumen del padrón educativo",),
            self.summary_title_font,
            QColor("#1E4D73"),
            CELL_FLAGS,
            widths=full_width,
            text_color=QColor("#FFFFFF"),
            minimum=36,
        )
        self._draw_row(
            (f"Generado: {generated_at} (hora local)",),
            self.summary_font,
            QColor("#F1F5F8"),
            CELL_FLAGS,
            widths=full_width,
        )
        self._draw_row(
            (
                " | ".join(
                    (
                        f"Colegios registrados: {_format_count(school_count)}",
                        f"Departamentos: {_format_count(region_count)}",
                        f"Provincias: {_format_count(province_count)}",
                        f"Distritos: {_format_count(district_count)}",
                    )
                ),
            ),
            self.summary_font,
            QColor("#F1F5F8"),
            CELL_FLAGS,
            widths=full_width,
        )
        levels = " | ".join(
            f"{EXCEL_LEVEL_LABELS[level]}: {_format_count(level_counts.get(level, 0))}"
            for level in ("primaria", "secundaria", "cetpro")
        )
        self._draw_row(
            (f"Colegios por nivel: {levels}",),
            self.summary_font,
            QColor("#F1F5F8"),
            CELL_FLAGS,
            widths=full_width,
        )
        for level, label in EXCEL_LEVEL_LABELS.items():
            if level not in {"primaria", "secundaria", "cetpro"} and level_counts.get(
                level, 0
            ):
                self._draw_row(
                    (f"{label}: {_format_count(level_counts[level])}",),
                    self.summary_font,
                    QColor("#F1F5F8"),
                    CELL_FLAGS,
                    widths=full_width,
                )
        self.y += 8

    def start_table(self, region, province, district, level, management, first_row):
        district_key = (region, province, district)
        self.current_district = district_key
        if district_key not in self.district_colors:
            index = len(self.district_colors)
            self.district_colors[district_key] = QColor.fromHsl(
                (index * 137) % 360,
                165 + 7 * ((index // 2160) % 6),
                50 + 3 * ((index // 360) % 6),
            )
        self.table_color = self.district_colors[district_key]
        self.current_heading = (
            f"Nivel: {level}",
            f"Gestión: {management}",
        )
        self.row_index = 0
        table_height = (
            self._heading_height()
            + self._row_height(self.headers, self.header_font)
            + self._row_height((1, *first_row), self.body_font)
        )
        titles = self._section_titles(district_key)
        title_heights = [
            self._row_height((text,), font, (sum(self.widths),))
            for text, font, _color in titles
        ]
        page_height = self.content_bottom - self.page_rect.y()
        required_height = table_height + sum(title_heights)
        if required_height > page_height:
            raise RuntimeError(
                "Una fila del colegio es demasiado alta para caber en una página PDF."
            )
        if self.y + required_height > self.content_bottom:
            self._next_page()
        for (text, font, color), height in zip(titles, title_heights):
            self._draw_section_title(text, font, color, height)
        self.last_district = district_key
        self._draw_table_headers()

    def draw_multilevel_summary(self, schools):
        self._draw_listing(
            "Colegios con varios niveles (datos exportados)",
            MULTILEVEL_HEADERS,
            (multilevel_values(school) for school in schools),
            (1.0, 1.0, 1.0, 0.75, 1.6, 0.8, 1.4),
        )

    def draw_distances(self, rows, options):
        method = "línea recta" if options.distance == "straight" else "carretera"
        if options.distance == "road":
            method += " (auto)" if options.transport == "auto" else " (a pie)"
        title = f"Distancias desde {options.origin.nombre} ({method}) · {options.origin.criterio}"
        self._draw_listing(
            title,
            DISTANCE_HEADERS,
            (
                (*row[:5], f"{row[5]:.2f}" if row[5] is not None else "—", row[6])
                for row in rows
            ),
            (1.0, 1.0, 1.0, 1.6, 0.8, 0.8, 1.0),
            new_page=True,
        )

    def _draw_listing(self, heading, headers, rows, ratios, *, new_page=False):
        first = next(rows, None)
        if first is None:
            return
        if new_page:
            self._next_page(QPageLayout.Orientation.Portrait)
        total_width = sum(self.widths)
        widths = tuple(total_width * ratio / sum(ratios) for ratio in ratios)
        title = (heading,)
        title_width = (total_width,)
        title_height = self._row_height(title, self.title_font, title_width)
        header_height = self._row_height(headers, self.header_font, widths)

        def draw_headers():
            self._draw_row(
                headers,
                self.header_font,
                QColor("#E5EDF3"),
                HEADER_FLAGS,
                widths=widths,
            )

        first_height = self._row_height(first, self.body_font, widths)
        page_height = self.content_bottom - self.page_rect.y()
        if title_height + header_height + first_height > page_height:
            raise RuntimeError("Una fila del resumen es demasiado alta para el PDF.")
        if self.y + title_height + header_height + first_height > self.content_bottom:
            self._next_page()
        self._draw_row(
            title,
            self.title_font,
            QColor("#1E4D73"),
            CELL_FLAGS,
            widths=title_width,
            text_color=QColor("#FFFFFF"),
        )
        draw_headers()
        for index, values in enumerate(chain((first,), rows)):
            row_height = self._row_height(values, self.body_font, widths)
            if header_height + row_height > page_height:
                raise RuntimeError(
                    "Una fila del resumen es demasiado alta para el PDF."
                )
            if self.y + row_height > self.content_bottom:
                self._next_page()
                draw_headers()
            self._draw_row(
                values,
                self.body_font,
                QColor("#FFFFFF" if index % 2 == 0 else "#F1F5F8"),
                CELL_FLAGS,
                widths=widths,
            )
        self.y += 8

    def draw_row(self, values, map_url=None):
        row_height = self._row_height((self.row_index + 1, *values), self.body_font)
        table_header_height = self._heading_height() + self._row_height(
            self.headers, self.header_font
        )
        if row_height + table_header_height > self.content_bottom - self.page_rect.y():
            raise RuntimeError(
                "Una fila del colegio es demasiado alta para caber en una página PDF."
            )
        if self.y + row_height > self.content_bottom:
            self._next_page()
            self._draw_table_headers()
        fill = QColor("#FFFFFF") if self.row_index % 2 == 0 else self._table_tint(0.06)
        if map_url:
            self._draw_row(
                (self.row_index + 1, *values),
                self.body_font,
                fill,
                CELL_FLAGS,
                link_url=map_url,
            )
        else:
            self._draw_row(
                (self.row_index + 1, *values), self.body_font, fill, CELL_FLAGS
            )
        self.row_index += 1

    def draw_empty(self):
        self._draw_row(self.headers, self.header_font, QColor("#E5EDF3"), HEADER_FLAGS)

    def finish(self):
        self._draw_footer()

    def _column_widths(self):
        available_width = self.page_rect.width()
        ratios = (
            COLUMN_WIDTH_RATIOS + (0.7,)
            if len(self.headers) > len(HEADERS)
            else COLUMN_WIDTH_RATIOS
        )
        total_ratio = sum(ratios)
        widths = [available_width * ratio / total_ratio for ratio in ratios]
        widths[-1] = available_width - sum(widths[:-1])
        return widths

    def _heading_height(self):
        return self._row_height(
            (self._heading_text(),),
            self.title_font,
            (sum(self.widths),),
            minimum=24,
        )

    def _section_titles(self, district_key):
        region, province, district = district_key
        previous = self.last_district
        titles = []
        if previous is None or previous[0] != region:
            titles.append(
                (f"Departamento: {region}", self.region_title_font, QColor("#172B3A"))
            )
        if previous is None or previous[:2] != district_key[:2]:
            titles.append(
                (f"Provincia: {province}", self.province_title_font, QColor("#172B3A"))
            )
        if previous != district_key:
            titles.append(
                (f"Distrito: {district}", self.district_title_font, self.table_color)
            )
        return titles

    def _draw_section_title(self, text, font, color, height):
        self.painter.save()
        self.painter.setFont(font)
        self.painter.setPen(color)
        rect = QRect(
            self.page_rect.x() + CELL_PADDING,
            round(self.y),
            round(sum(self.widths) - 2 * CELL_PADDING),
            round(height),
        )
        self.painter.drawText(rect, CELL_FLAGS, text)
        self.painter.restore()
        self.y += height
        self.page_has_content = True

    def _row_height(self, values, font, widths=None, minimum=24):
        widths = self.widths if widths is None else widths
        metrics = QFontMetrics(font, self.painter.device())
        heights = []
        for value, width in zip(values, widths):
            text_rect = QRect(
                0,
                0,
                max(1, int(width - 2 * CELL_PADDING)),
                max(1, self.page_rect.height()),
            )
            text = "" if value is None else str(value)
            heights.append(
                metrics.boundingRect(text_rect, WRAP_FLAGS, text).height()
                + 2 * CELL_PADDING
            )
        return max(minimum, *heights)

    def _draw_table_headers(self):
        self._draw_row(
            (self._heading_text(),),
            self.title_font,
            self.table_color,
            CELL_FLAGS,
            widths=(sum(self.widths),),
            text_color=QColor("#FFFFFF"),
            minimum=24,
        )
        self._draw_row(
            self.headers,
            self.header_font,
            self._table_tint(0.14),
            HEADER_FLAGS,
        )
        self.page_has_content = True

    def _table_tint(self, strength: float) -> QColor:
        return QColor.fromRgbF(
            1 - (1 - self.table_color.redF()) * strength,
            1 - (1 - self.table_color.greenF()) * strength,
            1 - (1 - self.table_color.blueF()) * strength,
        )

    def _heading_text(self):
        return ", ".join(self.current_heading or ())

    def _draw_row(
        self,
        values,
        font,
        fill,
        text_flags,
        widths=None,
        text_color=None,
        minimum=24,
        link_url=None,
    ):
        widths = self.widths if widths is None else widths
        row_height = self._row_height(values, font, widths, minimum)
        x = self.page_rect.x()
        self.painter.setFont(font)
        self.painter.setPen(QColor("#AEBBC5"))
        for index, (value, width) in enumerate(zip(values, widths)):
            rect = QRect(round(x), round(self.y), round(width), round(row_height))
            self.painter.fillRect(rect, fill)
            self.painter.drawRect(rect)
            self.painter.setPen(text_color or QColor("#172B3A"))
            text_rect = rect.adjusted(CELL_PADDING, 1, -CELL_PADDING, -1)
            if link_url and index == len(values) - 1:
                document = QTextDocument()
                document.setDocumentMargin(0)
                document.setDefaultFont(font)
                document.setHtml(
                    f'<a href="{escape(link_url, quote=True)}">Ver mapa</a>'
                )
                document.setTextWidth(text_rect.width())
                self.painter.save()
                self.painter.translate(
                    text_rect.x(),
                    text_rect.y()
                    + max(0, (text_rect.height() - document.size().height()) / 2),
                )
                document.drawContents(self.painter)
                self.painter.restore()
            else:
                self.painter.drawText(
                    text_rect,
                    text_flags,
                    "" if value is None else str(value),
                )
            self.painter.setPen(QColor("#AEBBC5"))
            x += width
        self.y += row_height
        self.page_has_content = True

    def _draw_footer(self):
        self.painter.save()
        self.painter.setFont(self.footer_font)
        self.painter.setPen(QColor("#667784"))
        footer_rect = QRect(
            self.page_rect.x(),
            self.content_bottom,
            self.page_rect.width(),
            FOOTER_HEIGHT,
        )
        self.painter.drawText(
            footer_rect,
            int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            f"Página {self.page_number}",
        )
        self.painter.restore()

    def _next_page(self, orientation=None):
        self._draw_footer()
        if orientation is not None and not self.writer.setPageOrientation(orientation):
            raise RuntimeError("No se pudo cambiar la orientación del archivo PDF.")
        if not self.writer.newPage():
            raise RuntimeError("No se pudo crear una página del archivo PDF.")
        if orientation is not None:
            self.page_rect = QRect(0, 0, self.writer.width(), self.writer.height())
            self.content_bottom = self.page_rect.height() - FOOTER_HEIGHT
            self.widths = self._column_widths()
        self.page_number += 1
        self.y = self.page_rect.y()
        self.page_has_content = False


def export_pdf(
    database_path: Path,
    output_path: Path,
    include_google_maps: bool = False,
    *,
    options: ExportOptions | None = None,
) -> None:
    if QGuiApplication.instance() is None:
        raise RuntimeError("La exportación PDF requiere una aplicación gráfica activa.")

    generated_at = datetime.now().astimezone().strftime("%d/%m/%Y %H:%M:%S")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix=".eduescale-pdf-",
        suffix=".pdf",
        dir=output_path.parent,
        delete=False,
    ) as temporary_file:
        temporary_path = Path(temporary_file.name)

    writer = None
    painter = None
    renderer = None
    try:
        writer = QPdfWriter(str(temporary_path))
        writer.setTitle("Padrón de instituciones educativas")
        writer.setCreator("EduEscale")
        writer.setResolution(PAGE_RESOLUTION)
        writer.setPageLayout(
            QPageLayout(
                QPageSize(QPageSize.PageSizeId.A4),
                QPageLayout.Orientation.Landscape,
                QMarginsF(
                    PAGE_MARGIN_MM,
                    PAGE_MARGIN_MM,
                    PAGE_MARGIN_MM,
                    PAGE_MARGIN_MM,
                ),
                QPageLayout.Unit.Millimeter,
            )
        )
        painter = QPainter(writer)
        if not painter.isActive():
            raise RuntimeError("No se pudo iniciar la generación del archivo PDF.")
        renderer = _PdfRenderer(writer, painter, include_google_maps)

        with closing(sqlite3.connect(database_path)) as database:
            (
                school_count,
                region_count,
                province_count,
                district_count,
            ) = database.execute(
                """
                SELECT COUNT(*),
                       COUNT(DISTINCT region),
                       (SELECT COUNT(*) FROM (
                           SELECT region, province FROM records
                           GROUP BY region, province
                       )),
                       (SELECT COUNT(*) FROM (
                           SELECT region, province, district FROM records
                           GROUP BY region, province, district
                       ))
                FROM records
                """
            ).fetchone()
            level_counts = dict(
                database.execute(
                    """
                    SELECT json_extract(payload, '$.nivel'), COUNT(*)
                    FROM records
                    GROUP BY json_extract(payload, '$.nivel')
                    """
                )
            )
            renderer.draw_summary(
                generated_at,
                school_count,
                region_count,
                province_count,
                district_count,
                level_counts,
            )
            with closing(multi_level_schools(database)) as summaries:
                renderer.draw_multilevel_summary(summaries)
            cursor = database.execute(
                f"""
                SELECT region, province, district, payload
                FROM records
                ORDER BY region COLLATE NOCASE,
                         province COLLATE NOCASE,
                         district COLLATE NOCASE,
                         {LEVEL_ORDER_SQL},
                         {MANAGEMENT_ORDER_SQL},
                         rowid
                """
            )
            current_district = None
            current_level = None
            current_management = None
            found_records = False
            for region, province, district, payload in cursor:
                item = json.loads(payload)
                level = item.get("nivel")
                if level not in EXCEL_LEVEL_LABELS:
                    raise ValueError(
                        f"Nivel educativo no admitido para PDF: {level!r}."
                    )
                management = management_group(item)

                district_key = (region, province, district)
                if district_key != current_district:
                    current_district = district_key
                    current_level = None
                    current_management = None

                values = [item[field] for field in EXCEL_FIELDS]
                map_url = google_maps_url(item) if include_google_maps else None
                if include_google_maps:
                    values.append("Ver mapa" if map_url else "")
                if level != current_level or management != current_management:
                    renderer.start_table(
                        region,
                        province,
                        district,
                        EXCEL_LEVEL_LABELS[level],
                        MANAGEMENT_LABELS[management],
                        values,
                    )
                    current_level = level
                    current_management = management
                renderer.draw_row(values, map_url)
                found_records = True

            if options is not None:
                with closing(distance_rows(database, options)) as distances:
                    renderer.draw_distances(distances, options)

        if not found_records:
            renderer.draw_empty()
        renderer.finish()
        renderer = None
        if painter.isActive():
            painter.end()
        painter = None
        writer = None

        with temporary_path.open("rb") as pdf_file:
            if pdf_file.read(5) != b"%PDF-":
                raise RuntimeError("El archivo temporal no es un PDF válido.")
        os.replace(temporary_path, output_path)
    finally:
        if painter is not None and painter.isActive():
            painter.end()
        renderer = None
        painter = None
        writer = None
        temporary_path.unlink(missing_ok=True)


def _format_count(value: int) -> str:
    return f"{value:,}".replace(",", ".")
