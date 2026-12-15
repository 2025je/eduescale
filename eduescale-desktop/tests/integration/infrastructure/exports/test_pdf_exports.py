import json
import sqlite3
from contextlib import closing

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication

from eduescale.infrastructure.exports import pdf as pdf_module
from eduescale.infrastructure.exports.pdf import _PdfRenderer


def test_pdf_row_order_increments_and_restarts_for_each_table(mocker):
    renderer = object.__new__(_PdfRenderer)
    renderer.page_rect = QRect(0, 0, 100, 100)
    renderer.content_bottom = 100
    renderer.y = 0
    renderer.row_index = 0
    renderer.district_colors = {}
    renderer.widths = [100]
    renderer.title_font = object()
    renderer.header_font = object()
    renderer.body_font = object()
    renderer.headers = pdf_module.HEADERS
    renderer._row_height = mocker.Mock(return_value=10)
    renderer._heading_height = mocker.Mock(return_value=10)
    renderer._section_titles = mocker.Mock(return_value=[])
    renderer._draw_table_headers = mocker.Mock()
    renderer._draw_row = mocker.Mock()
    renderer._next_page = mocker.Mock()

    renderer.start_table(
        "Loreto",
        "Maynas",
        "Iquitos",
        "Primaria",
        "Pública",
        ["Colegio 1"],
    )
    renderer.draw_row(["Colegio 1"])
    renderer.draw_row(["Colegio 2"])
    renderer.start_table(
        "Loreto", "Maynas", "Iquitos", "Primaria", "Parroquial", ["Colegio 3"]
    )
    renderer.draw_row(["Colegio 3"])
    renderer.start_table(
        "Loreto",
        "Maynas",
        "Iquitos",
        "Secundaria",
        "Pública",
        ["Colegio 4"],
    )
    renderer.draw_row(["Colegio 4"])

    assert [call.args[0] for call in renderer._draw_row.call_args_list] == [
        (1, "Colegio 1"),
        (2, "Colegio 2"),
        (1, "Colegio 3"),
        (1, "Colegio 4"),
    ]
    assert renderer.current_heading[-1] == "Gestión: Pública"
    renderer.start_table(
        "Loreto", "Maynas", "Iquitos", "Primaria", "Parroquial", ["Colegio 5"]
    )
    assert renderer.current_heading[-1] == "Gestión: Parroquial"


def test_pdf_keeps_next_district_table_on_page_when_it_fits(mocker):
    renderer = object.__new__(_PdfRenderer)
    renderer.page_rect = QRect(0, 0, 100, 100)
    renderer.content_bottom = 100
    renderer.y = 40
    renderer.page_has_content = True
    renderer.district_colors = {}
    renderer.widths = [100]
    renderer.title_font = object()
    renderer.header_font = object()
    renderer.body_font = object()
    renderer.headers = pdf_module.HEADERS
    renderer._row_height = mocker.Mock(return_value=10)
    renderer._heading_height = mocker.Mock(return_value=10)
    renderer._section_titles = mocker.Mock(return_value=[])
    renderer._draw_table_headers = mocker.Mock()
    renderer._next_page = mocker.Mock()

    renderer.start_table(
        "Loreto",
        "Maynas",
        "Nauta",
        "Primaria",
        "Pública",
        ["Colegio de otro distrito"],
    )

    renderer._next_page.assert_not_called()
    renderer._draw_table_headers.assert_called_once()


def test_pdf_moves_district_title_with_its_first_table(mocker):
    renderer = object.__new__(_PdfRenderer)
    renderer.page_rect = QRect(0, 0, 100, 100)
    renderer.content_bottom = 100
    renderer.y = 65
    renderer.district_colors = {}
    renderer.widths = [100]
    renderer.header_font = object()
    renderer.body_font = object()
    renderer.headers = pdf_module.HEADERS
    renderer._row_height = mocker.Mock(return_value=10)
    renderer._heading_height = mocker.Mock(return_value=10)
    renderer._section_titles = mocker.Mock(
        return_value=[("Distrito: Punchana", None, None)]
    )
    renderer._draw_section_title = mocker.Mock()
    renderer._draw_table_headers = mocker.Mock()
    renderer._next_page = mocker.Mock()

    renderer.start_table(
        "Loreto", "Maynas", "Punchana", "Primaria", "Pública", ["Colegio"]
    )

    renderer._next_page.assert_called_once()
    renderer._draw_section_title.assert_called_once()
    renderer._draw_table_headers.assert_called_once()


def test_pdf_summary_includes_generation_time_and_dataset_counts(mocker):
    renderer = object.__new__(_PdfRenderer)
    renderer.widths = [50, 50]
    renderer.y = 0
    renderer.summary_title_font = object()
    renderer.summary_font = object()
    renderer._draw_row = mocker.Mock()

    renderer.draw_summary(
        "13/11/2026 11:38:33",
        school_count=1200,
        region_count=1,
        province_count=2,
        district_count=3,
        level_counts={"primaria": 1100, "secundaria": 100},
    )

    assert [call.args[0][0] for call in renderer._draw_row.call_args_list] == [
        "Resumen del padrón educativo",
        "Generado: 13/11/2026 11:38:33 (hora local)",
        "Colegios registrados: 1.200 | Departamentos: 1 | Provincias: 2 | Distritos: 3",
        "Colegios por nivel: Primaria: 1.100 | Secundaria: 100 | CETPRO: 0",
    ]


def test_pdf_orders_levels_and_management_as_requested(mocker, tmp_path):
    if QGuiApplication.instance() is None:
        QGuiApplication([])

    database_path = tmp_path / "schools.sqlite3"
    output_path = tmp_path / "schools.pdf"
    schools = [
        ("inicial", "publica", "A1"),
        ("secundaria", "publica", "A1"),
        ("secundaria", "privada", None),
        ("secundaria", "publica", "A4"),
        ("primaria", "publica", "A1"),
        ("primaria", "privada", None),
        ("primaria", "publica", "A4"),
        ("cetpro", "publica", "A4"),
    ]
    with closing(sqlite3.connect(database_path)) as database:
        database.execute(
            "CREATE TABLE records "
            "(region TEXT, province TEXT, district TEXT, payload TEXT)"
        )
        database.executemany(
            "INSERT INTO records (region, province, district, payload) "
            "VALUES (?, ?, ?, ?)",
            [
                (
                    "Loreto",
                    "Maynas",
                    "Iquitos",
                    json.dumps(
                        {
                            "nombre": f"Colegio {index}",
                            "direccion": "",
                            "localidad": "",
                            "cp": "",
                            "turno": "",
                            "alumnos": 1,
                            "secciones": 1,
                            "nivel": level,
                            "gestion": management,
                            "gestion_dependencia": dependency,
                        }
                    ),
                )
                for index, (level, management, dependency) in enumerate(schools)
            ],
        )
        database.commit()

    tables = []

    class _RendererSpy:
        def __init__(self, _writer, _painter, _include_google_maps):
            pass

        def draw_summary(self, *_args):
            pass

        def draw_multilevel_summary(self, _schools):
            pass

        def start_table(self, _region, _province, _district, level, management, _row):
            tables.append((level, management))

        def draw_row(self, _row, _map_url):
            pass

        def draw_empty(self):
            pass

        def finish(self):
            pass

    mocker.patch.object(pdf_module, "_PdfRenderer", _RendererSpy)
    pdf_module.export_pdf(database_path, output_path)

    assert tables == [
        ("Secundaria", "Pública"),
        ("Secundaria", "Particular"),
        ("Secundaria", "Parroquial"),
        ("Primaria", "Pública"),
        ("Primaria", "Particular"),
        ("Primaria", "Parroquial"),
        ("CETPRO", "Parroquial"),
        ("Inicial", "Pública"),
    ]


def test_pdf_colors_tables_by_district_across_levels_and_pages(mocker, tmp_path):
    database_path = tmp_path / "schools.sqlite3"
    output_path = tmp_path / "schools.pdf"
    school = {
        "nombre": "Colegio",
        "direccion": "",
        "localidad": "",
        "cp": "",
        "turno": "",
        "alumnos": 1,
        "secciones": 1,
        "nivel": "secundaria",
        "gestion": "publica",
        "gestion_dependencia": "A1",
    }
    with closing(sqlite3.connect(database_path)) as database:
        database.execute(
            "CREATE TABLE records "
            "(region TEXT, province TEXT, district TEXT, payload TEXT)"
        )
        database.executemany(
            "INSERT INTO records VALUES (?, ?, ?, ?)",
            [("Loreto", "Maynas", "Iquitos", json.dumps(school)) for _ in range(60)]
            + [
                (
                    "Loreto",
                    "Maynas",
                    "Iquitos",
                    json.dumps({**school, "nivel": "primaria"}),
                ),
                ("Loreto", "Maynas", "Punchana", json.dumps(school)),
                ("Loreto", "Otra provincia", "Iquitos", json.dumps(school)),
                ("Ucayali", "Maynas", "Iquitos", json.dumps(school)),
            ],
        )
        database.commit()

    headings = []
    section_titles = []
    original_draw_row = _PdfRenderer._draw_row
    original_draw_section_title = _PdfRenderer._draw_section_title

    def record_section_title(renderer, text, font, color, height):
        section_titles.append(
            (
                renderer.current_district,
                renderer.page_number,
                text,
                font.pointSizeF(),
                color.name(),
            )
        )
        original_draw_section_title(renderer, text, font, color, height)

    def record_draw_row(renderer, values, font, fill, text_flags, **kwargs):
        if isinstance(values[0], str) and values[0].startswith("Nivel:"):
            headings.append(
                (
                    renderer.current_district,
                    renderer.current_heading,
                    renderer.page_number,
                    fill.name(),
                    values[0],
                )
            )
        original_draw_row(renderer, values, font, fill, text_flags, **kwargs)

    mocker.patch.object(_PdfRenderer, "_draw_row", record_draw_row)
    mocker.patch.object(_PdfRenderer, "_draw_section_title", record_section_title)
    pdf_module.export_pdf(database_path, output_path)

    assert output_path.read_bytes().startswith(b"%PDF-")
    colors_by_district = {}
    for district, _heading, _page, color, text in headings:
        colors_by_district.setdefault(district, set()).add(color)
        assert text.startswith("Nivel: ")
        assert ", Gestión: " in text
        assert "Distrito:" not in text
        assert "Provincia:" not in text
        assert "Departamento:" not in text
    assert len(colors_by_district) == 4
    assert all(len(colors) == 1 for colors in colors_by_district.values())
    assert len({next(iter(colors)) for colors in colors_by_district.values()}) == 4
    iquitos = [
        (heading, page)
        for district, heading, page, _color, _text in headings
        if district == ("Loreto", "Maynas", "Iquitos")
    ]
    assert len({page for _, page in iquitos}) > 1
    assert {heading[0] for heading, _ in iquitos} == {
        "Nivel: Primaria",
        "Nivel: Secundaria",
    }
    assert [text for _district, _page, text, _size, _color in section_titles] == [
        "Departamento: Loreto",
        "Provincia: Maynas",
        "Distrito: Iquitos",
        "Distrito: Punchana",
        "Provincia: Otra provincia",
        "Distrito: Iquitos",
        "Departamento: Ucayali",
        "Provincia: Maynas",
        "Distrito: Iquitos",
    ]
    for district, _page, text, size, color in section_titles:
        if text.startswith("Departamento:"):
            assert size == 14 and color == "#172b3a"
        elif text.startswith("Provincia:"):
            assert size == 11 and color == "#172b3a"
        else:
            assert size == 9.5
            assert color in colors_by_district[district]
    iquitos_title_pages = [
        page
        for district, page, text, _size, _color in section_titles
        if district == ("Loreto", "Maynas", "Iquitos") and text.startswith("Distrito:")
    ]
    assert len(iquitos_title_pages) == 1
    assert len({page for _, page in iquitos}) > len(iquitos_title_pages)


def test_pdf_district_palette_remains_distinct_and_readable(mocker):
    renderer = object.__new__(_PdfRenderer)
    renderer.district_colors = {}
    renderer.widths = [100]
    renderer.page_rect = QRect(0, 0, 100, 100)
    renderer.content_bottom = 100
    renderer.y = 0
    renderer.header_font = object()
    renderer.body_font = object()
    renderer.headers = pdf_module.HEADERS
    renderer._row_height = mocker.Mock(return_value=10)
    renderer._heading_height = mocker.Mock(return_value=10)
    renderer._section_titles = mocker.Mock(return_value=[])
    renderer._draw_table_headers = mocker.Mock()

    for index in range(2000):
        renderer.start_table(
            "Región", "Provincia", str(index), "Primaria", "Pública", ["Colegio"]
        )

    colors = renderer.district_colors.values()
    assert len({color.name() for color in colors}) == 2000
    for color in colors:
        channels = [component / 255 for component in color.getRgb()[:3]]
        linear = [
            value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
            for value in channels
        ]
        luminance = sum(
            weight * value for weight, value in zip((0.2126, 0.7152, 0.0722), linear)
        )
        assert 1.05 / (luminance + 0.05) >= 4.5
