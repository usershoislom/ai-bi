"""
Экспорт графиков чата в .xlsx.

Каждый график из raw_json["charts"] превращается в отдельный лист:
таблица с данными сверху + встроенная диаграмма Excel под ней.
Легенда диаграммы идёт в том же порядке, что и колонки таблицы
(xlsxwriter добавляет серии в легенду в порядке add_series, поэтому
это гарантировано просто порядком вызовов ниже — без ручной подгонки).
"""

import re
from io import BytesIO

import xlsxwriter

# Единая палитра для всех графиков (серии, секторы pie, столбцы).
PALETTE = [
    "#2563EB",
    "#22C55E",
    "#F59E0B",
    "#EF4444",
    "#8B5CF6",
    "#14B8A6",
    "#EC4899",
    "#64748B",
]

# Фиксированные цвета для конкретных категорий/серий — если название (без
# учёта регистра) совпадает с ключом, всегда берётся указанный цвет, а не
# следующий по очереди цвет из PALETTE. Остальные категории/серии продолжают
# циклически брать цвета из PALETTE, пропуская зарезервированные под override.
CATEGORY_COLOR_OVERRIDES = {
    "женщины": "#EC4899",
}


def _palette_without_overrides() -> list[str]:
    """PALETTE без цветов, уже закреплённых в CATEGORY_COLOR_OVERRIDES — чтобы
    один и тот же цвет не попал одновременно и в override, и в обычный цикл."""
    reserved = set(CATEGORY_COLOR_OVERRIDES.values())
    return [c for c in PALETTE if c not in reserved] or PALETTE


def _resolve_color(
    label: str, fallback_index: int, fallback_palette: list[str]
) -> str:
    """Цвет для категории/серии: override по имени, иначе — очередной цвет палитры."""
    key = (label or "").strip().lower()
    if key in CATEGORY_COLOR_OVERRIDES:
        return CATEGORY_COLOR_OVERRIDES[key]
    return fallback_palette[fallback_index % len(fallback_palette)]


# Акцентный цвет для шапки таблицы и заголовков — нейтральный, отдельно
# от палитры данных, чтобы не конкурировать с цветами серий на графике.
ACCENT_COLOR = "#1E293B"
CHART_STYLE = 10

CHART_TYPE_MAP = {
    "bar": "column",
    "bar_horizontal": "bar",
    "line": "line",
    "pie": "pie",
}

_INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
# Excel также запрещает апостроф/кавычку в начале ИЛИ конце имени листа
# (в середине — можно, это нормально для узбекских слов вроде bo'yicha).
_EDGE_QUOTE_CHARS = "'’‘`´\""
HEADER_ROW = 2  # 0-indexed: строка 3 в Excel (строка 1 — заголовок графика)


def _strip_edge_quotes(name: str) -> str:
    return name.strip(_EDGE_QUOTE_CHARS + " ")


def _safe_sheet_name(title: str, used: set) -> str:
    """Excel: до 31 символа, без спецсимволов, без апострофа на краях, уникальное имя листа."""
    cleaned = (
        _strip_edge_quotes(
            _INVALID_SHEET_CHARS.sub(" ", title or "Chart").strip()
        )
        or "Chart"
    )
    # Обрезка до 31 символа может сама оставить апостроф на новом конце
    # строки (например, "...Ro'yxatdan o'" при обрезке "o'zi") — поэтому
    # стрипаем края ещё раз уже после truncate.
    base = _strip_edge_quotes(cleaned[:31]) or "Chart"

    name = base
    i = 1
    while name in used:
        suffix = f" ({i})"
        candidate = _strip_edge_quotes(base[: 31 - len(suffix)]) or "Chart"
        name = candidate + suffix
        i += 1

    used.add(name)
    return name


def _build_formats(workbook) -> dict:
    """Форматы ячеек таблицы (единый акцентный цвет для всех листов)."""
    return {
        "sheet_title": workbook.add_format(
            {
                "bold": True,
                "font_size": 14,
                "font_color": ACCENT_COLOR,
            }
        ),
        "header": workbook.add_format(
            {
                "bold": True,
                "font_color": "#FFFFFF",
                "bg_color": ACCENT_COLOR,
                "align": "center",
                "valign": "vcenter",
                "border": 1,
                "border_color": "#D9D9D9",
            }
        ),
        "category": workbook.add_format(
            {
                "align": "left",
                "valign": "vcenter",
                "border": 1,
                "border_color": "#D9D9D9",
            }
        ),
        "value": workbook.add_format(
            {
                "align": "right",
                "valign": "vcenter",
                "border": 1,
                "border_color": "#D9D9D9",
                "num_format": "#,##0",
            }
        ),
    }


def _write_data_table(
    workbook, worksheet, formats, chart: dict
) -> tuple[int, int]:
    """
    Пишет заголовок графика + таблицу данных на лист.
    Возвращает (число_строк_данных, число_серий) для последующего построения диаграммы.
    """
    categories = chart.get("xAxis") or []
    series_list = chart.get("series") or []
    n_series = len(series_list)

    worksheet.write(0, 0, chart.get("title") or "", formats["sheet_title"])

    worksheet.write(HEADER_ROW, 0, "Категория", formats["header"])
    for col, series in enumerate(series_list, start=1):
        worksheet.write(
            HEADER_ROW,
            col,
            series.get("name") or f"Серия {col}",
            formats["header"],
        )

    for row_offset, category in enumerate(categories):
        row = HEADER_ROW + 1 + row_offset
        worksheet.write(row, 0, category, formats["category"])
        for col, series in enumerate(series_list, start=1):
            data = series.get("data") or []
            value = data[row_offset] if row_offset < len(data) else None
            worksheet.write(row, col, value, formats["value"])

    # Закрепляем только строку заголовка таблицы — закрепление колонки
    # рисует поверх обычной сетки жирную разделительную линию, которая
    # выглядит как лишняя граница между A и B.
    worksheet.freeze_panes(HEADER_ROW + 1, 0)
    worksheet.autofit()  # нативный autofit xlsxwriter — без ручного расчёта ширины

    return len(categories), n_series


def _build_chart(
    workbook, sheet_name: str, chart: dict, n_rows: int, n_series: int
):
    """Создаёт и стилизует объект диаграммы xlsxwriter для одного графика."""
    xlsx_type = CHART_TYPE_MAP.get(chart.get("type"))
    if xlsx_type is None or n_rows == 0 or n_series == 0:
        return None

    excel_chart = workbook.add_chart({"type": xlsx_type})
    palette = _palette_without_overrides()

    first_data_row = HEADER_ROW + 1
    last_data_row = HEADER_ROW + n_rows
    categories_range = [sheet_name, first_data_row, 0, last_data_row, 0]
    category_labels = chart.get("xAxis") or []

    for i in range(n_series):
        col = i + 1
        series_name = (chart.get("series") or [{}])[i].get("name", "")
        color = _resolve_color(series_name, i, palette)
        series_config = {
            "name": [sheet_name, HEADER_ROW, col],
            "categories": categories_range,
            "values": [sheet_name, first_data_row, col, last_data_row, col],
        }

        if xlsx_type == "line":
            # У line-графика цвет — это сама линия (line), а не заливка (fill).
            # border у линейных серий и есть та самая видимая линия, поэтому
            # "border": {"none": True} убирал бы её полностью — не задаём.
            series_config["line"] = {"color": color, "width": 2.25}
            series_config["marker"] = {
                "type": "circle",
                "size": 6,
                "fill": {"color": color},
                "border": {"color": color},
            }
        else:
            series_config["fill"] = {"color": color}
            series_config["border"] = {"none": True}

        if xlsx_type == "pie":
            # У pie цвет закреплён не за серией, а за каждой отдельной
            # категорией (сектором) — поэтому override ищем по xAxis, а не
            # по имени серии.
            series_config["points"] = [
                {
                    "fill": {
                        "color": _resolve_color(
                            (
                                category_labels[j]
                                if j < len(category_labels)
                                else ""
                            ),
                            j,
                            palette,
                        )
                    }
                }
                for j in range(n_rows)
            ]
            series_config["data_labels"] = {
                "percentage": True,
                "font": {"size": 9},
            }

        excel_chart.add_series(series_config)

    excel_chart.set_title(
        {
            "name": chart.get("title") or "",
            "name_font": {"size": 13, "bold": True, "color": ACCENT_COLOR},
        }
    )
    excel_chart.set_style(CHART_STYLE)
    excel_chart.set_size(
        {"width": 720, "height": max(320, min(680, 34 * n_rows))}
    )

    # Легенда снизу, в порядке серий — совпадает с порядком колонок таблицы.
    excel_chart.set_legend(
        {"position": "bottom", "font": {"size": 10, "color": "#404040"}}
    )

    if xlsx_type != "pie":
        excel_chart.set_x_axis({"num_font": {"size": 9, "color": "#404040"}})
        excel_chart.set_y_axis(
            {
                "num_font": {"size": 9, "color": "#404040"},
                "major_gridlines": {
                    "visible": True,
                    "line": {"color": "#E7E6E6"},
                },
            }
        )
        excel_chart.set_plotarea(
            {"fill": {"none": True}, "border": {"none": True}}
        )

    return excel_chart


def export_to_xlsx(raw_json: dict) -> BytesIO:
    """
    Строит .xlsx из raw_json["charts"]: один лист на график —
    таблица данных сверху, диаграмма под ней.
    """
    charts = (raw_json or {}).get("charts") or []

    buffer = BytesIO()
    workbook = xlsxwriter.Workbook(buffer, {"in_memory": True})

    formats = _build_formats(workbook)
    used_names: set[str] = set()

    if not charts:
        workbook.add_worksheet("Нет данных")

    for chart in charts:
        sheet_name = _safe_sheet_name(
            chart.get("title") or "Chart", used_names
        )
        worksheet = workbook.add_worksheet(sheet_name)
        worksheet.hide_gridlines(2)

        n_rows, n_series = _write_data_table(
            workbook, worksheet, formats, chart
        )
        excel_chart = _build_chart(
            workbook, sheet_name, chart, n_rows, n_series
        )
        if excel_chart is not None:
            anchor_row = HEADER_ROW + n_rows + 2
            worksheet.insert_chart(anchor_row, 0, excel_chart)

    workbook.close()
    buffer.seek(0)
    return buffer


# import re
# from io import BytesIO

# from openpyxl import Workbook
# from openpyxl.chart import BarChart, LineChart, PieChart, Reference
# from openpyxl.utils import get_column_letter

# _INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")


# def _safe_sheet_title(title: str, used: set) -> str:
#     """Excel требует <=31 символа и без спецсимволов в имени листа, плюс уникальность."""
#     title = _INVALID_SHEET_CHARS.sub(" ", title or "Chart").strip()
#     title = title[:31] or "Chart"
#     base, i = title, 1
#     while title in used:
#         suffix = f" ({i})"
#         title = base[: 31 - len(suffix)] + suffix
#         i += 1
#     used.add(title)
#     return title


# def _build_excel_chart(chart_type: str):
#     if chart_type == "bar":
#         c = BarChart()
#         c.type = "col"
#         return c
#     if chart_type == "bar_horizontal":
#         c = BarChart()
#         c.type = "bar"
#         return c
#     if chart_type == "line":
#         return LineChart()
#     if chart_type == "pie":
#         return PieChart()
#     return None


# def _write_chart_sheet(wb: Workbook, chart: dict, used_titles: set) -> None:
#     title = chart.get("title") or "Chart"
#     ws = wb.create_sheet(_safe_sheet_title(title, used_titles))

#     categories = chart.get("xAxis") or []
#     series_list = chart.get("series") or []

#     ws.cell(row=1, column=1, value=chart.get("title") or "")

#     header_row = 2
#     ws.cell(row=header_row, column=1, value="Категория")
#     for col_idx, series in enumerate(series_list, start=2):
#         ws.cell(row=header_row, column=col_idx, value=series.get("name") or f"Серия {col_idx - 1}")

#     for row_offset, category in enumerate(categories):
#         row_idx = header_row + 1 + row_offset
#         ws.cell(row=row_idx, column=1, value=category)
#         for col_idx, series in enumerate(series_list, start=2):
#             data = series.get("data") or []
#             value = data[row_offset] if row_offset < len(data) else None
#             ws.cell(row=row_idx, column=col_idx, value=value)

#     if not categories or not series_list:
#         return

#     excel_chart = _build_excel_chart(chart.get("type"))
#     if excel_chart is None:
#         return

#     last_row = header_row + len(categories)
#     last_col = 1 + len(series_list)

#     excel_chart.title = chart.get("title") or ""
#     data_ref = Reference(ws, min_col=2, max_col=last_col, min_row=header_row, max_row=last_row)
#     cats_ref = Reference(ws, min_col=1, max_col=1, min_row=header_row + 1, max_row=last_row)
#     excel_chart.add_data(data_ref, titles_from_data=True)
#     excel_chart.set_categories(cats_ref)

#     anchor_col = get_column_letter(last_col + 2)
#     ws.add_chart(excel_chart, f"{anchor_col}2")


# def export_to_xlsx(raw_json: dict) -> BytesIO:
#     """
#     Строит .xlsx: отдельный лист под каждый график из raw_json["charts"],
#     на листе — таблица данных + встроенная диаграмма Excel.
#     """
#     charts = (raw_json or {}).get("charts") or []

#     wb = Workbook()
#     wb.remove(wb.active)

#     used_titles: set[str] = set()
#     for chart in charts:
#         _write_chart_sheet(wb, chart, used_titles)

#     if not charts:
#         wb.create_sheet("Нет данных")

#     buffer = BytesIO()
#     wb.save(buffer)
#     buffer.seek(0)
#     return buffer


import csv
import io


def export_to_csv(raw_json: dict) -> str:
    """
    Единый CSV со всеми графиками из raw_json["charts"].
    Каждая секция начинается с заголовка графика, разделена пустой строкой.
    """
    charts = (raw_json or {}).get("charts") or []

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")

    if not charts:
        writer.writerow(["Нет данных"])
        return buffer.getvalue()

    for i, chart in enumerate(charts):
        if i > 0:
            writer.writerow([])

        writer.writerow([chart.get("title") or ""])

        categories = chart.get("xAxis") or []
        series_list = chart.get("series") or []

        header = ["Категория"] + [
            s.get("name") or f"Серия {j + 1}"
            for j, s in enumerate(series_list)
        ]
        writer.writerow(header)

        for idx, category in enumerate(categories):
            row = [category]
            for s in series_list:
                data = s.get("data") or []
                row.append(data[idx] if idx < len(data) else "")
            writer.writerow(row)

    return buffer.getvalue()
