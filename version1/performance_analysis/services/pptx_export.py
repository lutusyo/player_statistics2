from datetime import date
from io import BytesIO

from django.core.files.storage import default_storage
from django.http import HttpResponse

from PIL import Image as PILImage
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import (
    XL_CHART_TYPE,
    XL_LABEL_POSITION,
    XL_LEGEND_POSITION,
    XL_MARKER_STYLE,
)
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


# ----------------------------------------------------------------------
# SETTINGS
# ----------------------------------------------------------------------

# analysis_detail.html currently shows ONE squad photo (the multi-period
# version is commented out). Keep the deck consistent with the page.
# Set to True to add a slide for every selected squad photo.
SHOW_ALL_SQUAD_PHOTOS = False

# The "Period Comparison" block is commented out in analysis_detail.html.
# Set to True to include it in the deck again.
INCLUDE_PERIOD_COMPARISON = False


# ----------------------------------------------------------------------
# COLOURS
# ----------------------------------------------------------------------

NAVY = RGBColor(23, 54, 93)
BLUE = RGBColor(68, 114, 196)
SKY_BLUE = RGBColor(79, 185, 255)       # same blue as the Games Summary header
LIGHT_BLUE = RGBColor(217, 234, 247)
WHITE = RGBColor(255, 255, 255)
DARK = RGBColor(45, 45, 45)
GREY = RGBColor(110, 110, 110)
LIGHT_GREY = RGBColor(243, 245, 247)
MID_GREY = RGBColor(222, 226, 230)

GREEN = RGBColor(198, 239, 206)
RED = RGBColor(255, 199, 206)
YELLOW = RGBColor(255, 235, 156)

DARK_GREEN = RGBColor(40, 140, 70)
DARK_RED = RGBColor(192, 0, 0)
AMBER = RGBColor(214, 160, 0)

PIE_COLORS = {
    "win": RGBColor(40, 167, 69),
    "draw": RGBColor(255, 193, 7),
    "lose": RGBColor(220, 53, 69),
}
CHART_RED = RGBColor(220, 53, 69)

RESULT_COLOR_MAP = {
    "success": GREEN,
    "danger": RED,
    "warning": YELLOW,
}

SEVERITY_COLOR_MAP = {
    "positive": GREEN,
    "critical": RED,
    "warning": YELLOW,
}

STATUS_COLOR_MAP = {
    "IMPROVING": GREEN,
    "DECLINING": RED,
}


# ----------------------------------------------------------------------
# SMALL HELPERS
# ----------------------------------------------------------------------

def fmt(value, suffix=""):
    """Format a value for display; None / empty becomes '-'."""
    if value is None or value == "":
        return "-"
    return f"{value}{suffix}"


def fmt_date(value):
    try:
        return date.fromisoformat(str(value)).strftime("%d %b %Y")
    except (TypeError, ValueError):
        return fmt(value)


def fmt_change(value):
    try:
        return f"{float(value):+.2f}"
    except (TypeError, ValueError):
        return fmt(value)


def get_team_label(item):
    team_name = item.get("team_name", "-")
    age_group = item.get("age_group")

    if age_group:
        return f"{team_name} ({age_group})"

    return team_name


def load_photo_bytes(photo):
    path = photo.get("photo_path")

    if not path:
        return None

    try:
        if default_storage.exists(path):
            with default_storage.open(path, "rb") as image_file:
                return image_file.read()
    except Exception:
        return None

    return None


# ----------------------------------------------------------------------
# LOW LEVEL DRAWING HELPERS
# ----------------------------------------------------------------------

def add_background(slide, color=WHITE):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_text(slide, text, x, y, w, h, size=16,
             color=DARK, bold=False, align=PP_ALIGN.LEFT):
    box = slide.shapes.add_textbox(
        Inches(x), Inches(y), Inches(w), Inches(h)
    )

    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(0.05)
    frame.margin_right = Inches(0.05)

    paragraph = frame.paragraphs[0]
    paragraph.alignment = align

    run = paragraph.add_run()
    run.text = str(text if text is not None else "-")
    run.font.name = "Arial"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color

    return box


def add_header(slide, title, subtitle=None):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        0, 0,
        Inches(13.333), Inches(0.85)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = NAVY
    shape.line.fill.background()

    add_text(
        slide, title,
        0.55, 0.15, 12.2, 0.35,
        size=22, color=WHITE, bold=True
    )

    if subtitle:
        add_text(
            slide, subtitle,
            0.58, 0.53, 12, 0.2,
            size=9, color=LIGHT_BLUE
        )


def add_footer(slide, page):
    add_text(
        slide,
        f"Football Performance Analysis  |  {page}",
        0.55, 7.18, 12.2, 0.2,
        size=8, color=GREY,
    )


def new_slide(prs, title, subtitle=None):
    """Blank slide with background, header and a correct page number."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_background(slide)
    add_header(slide, title, subtitle)
    add_footer(slide, len(prs.slides))
    return slide


def add_section_title(slide, title, x=0.6, y=1.1, w=12, size=15):
    add_text(slide, title, x, y, w, 0.35, size=size, color=NAVY, bold=True)


def add_empty_message(slide, message, y=2.0):
    add_text(
        slide, message,
        0.8, y, 11.7, 0.6,
        size=13, color=GREY,
        align=PP_ALIGN.CENTER,
    )


def add_note(slide, text, y=6.7, size=10):
    add_text(slide, text, 0.55, y, 12.2, 0.4, size=size, color=GREY)


def add_metric_card(slide, x, y, title, value, color=BLUE):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(x), Inches(y),
        Inches(2.8), Inches(1.15),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = LIGHT_BLUE
    shape.line.color.rgb = LIGHT_BLUE

    add_text(
        slide, title,
        x + 0.12, y + 0.15, 2.55, 0.25,
        size=10, color=GREY, bold=True,
        align=PP_ALIGN.CENTER,
    )

    add_text(
        slide, value,
        x + 0.12, y + 0.48, 2.55, 0.42,
        size=22, color=color, bold=True,
        align=PP_ALIGN.CENTER,
    )


def _style_cell(cell, text, fill, font_color, size,
                bold=False, align=PP_ALIGN.CENTER):
    cell.text = str(text if text is not None else "-")
    cell.fill.solid()
    cell.fill.fore_color.rgb = fill
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(0.05)
    cell.margin_right = Inches(0.05)

    for paragraph in cell.text_frame.paragraphs:
        paragraph.alignment = align

        for run in paragraph.runs:
            run.font.name = "Arial"
            run.font.size = Pt(size)
            run.font.bold = bold
            run.font.color.rgb = font_color


def add_table(slide, headers, rows, x=0.55, y=1.35, w=12.2,
              row_height=0.38, font_size=9, row_colors=None,
              col_widths=None, header_color=NAVY,
              left_align_cols=(), bold_first_col=False):
    """
    Draw a table.

    col_widths      relative widths, e.g. [2, 1, 1, 6]
    left_align_cols indexes of columns that should be left aligned
    row_colors      one RGBColor (or None) per data row
    """
    if not headers:
        return None

    row_count = len(rows) + 1

    table = slide.shapes.add_table(
        row_count,
        len(headers),
        Inches(x), Inches(y),
        Inches(w), Inches(row_height * row_count),
    ).table

    if col_widths:
        total = float(sum(col_widths))
        widths = [w * c / total for c in col_widths]
    else:
        widths = [w / len(headers)] * len(headers)

    for column, width in zip(table.columns, widths):
        column.width = Inches(width)

    for row in table.rows:
        row.height = Inches(row_height)

    # HEADER
    for col, header in enumerate(headers):
        _style_cell(
            table.cell(0, col), header,
            fill=header_color, font_color=WHITE,
            size=font_size, bold=True,
        )

    # DATA ROWS
    for row_index, row in enumerate(rows, start=1):
        custom = None

        if row_colors and row_index <= len(row_colors):
            custom = row_colors[row_index - 1]

        fill = custom or (WHITE if row_index % 2 else LIGHT_GREY)

        padded = list(row) + [None] * (len(headers) - len(row))

        for col_index in range(len(headers)):
            _style_cell(
                table.cell(row_index, col_index),
                padded[col_index] if padded[col_index] is not None else "-",
                fill=fill, font_color=DARK, size=font_size,
                bold=(bold_first_col and col_index == 0),
                align=(
                    PP_ALIGN.LEFT
                    if col_index in left_align_cols
                    else PP_ALIGN.CENTER
                ),
            )

    return table


def add_paged_table(prs, title, headers, rows, subtitle=None,
                    rows_per_slide=10, row_height=0.45, font_size=9,
                    row_colors=None, col_widths=None, header_color=NAVY,
                    left_align_cols=(), footnote=None,
                    empty_message="No data available.",
                    x=0.45, w=12.4, y=1.4, bold_first_col=False):
    """Split a long table over as many slides as needed."""
    if not rows:
        slide = new_slide(prs, title, subtitle)
        add_empty_message(slide, empty_message)
        if footnote:
            add_note(slide, footnote)
        return

    for start in range(0, len(rows), rows_per_slide):
        chunk = rows[start:start + rows_per_slide]
        chunk_colors = (
            row_colors[start:start + rows_per_slide] if row_colors else None
        )

        slide = new_slide(
            prs,
            title if start == 0 else f"{title} (Continued)",
            subtitle,
        )

        add_table(
            slide, headers, chunk,
            x=x, y=y, w=w,
            row_height=row_height, font_size=font_size,
            row_colors=chunk_colors, col_widths=col_widths,
            header_color=header_color,
            left_align_cols=left_align_cols,
            bold_first_col=bold_first_col,
        )

        if footnote:
            add_note(slide, footnote)


# ----------------------------------------------------------------------
# CHART HELPERS
# ----------------------------------------------------------------------

def add_pie_chart(slide, pie, title, x, y, w, h):
    """Win / draw / lose pie chart (matches the pie in the web page)."""
    labels = pie.get("labels", [])
    values = pie.get("values", [])
    percentages = pie.get("percentages", [])
    color_keys = ["win", "draw", "lose"]

    categories, data, colors = [], [], []

    for i, name in enumerate(labels):
        value = values[i] if i < len(values) else 0
        pct = percentages[i] if i < len(percentages) else 0

        if not value:
            continue

        categories.append(f"{name} \u2013 {pct}% ({value})")
        data.append(value)
        colors.append(PIE_COLORS[color_keys[i % 3]])

    if not data:
        return

    chart_data = CategoryChartData()
    chart_data.categories = categories
    chart_data.add_series("Results", data)

    chart = slide.shapes.add_chart(
        XL_CHART_TYPE.PIE, Inches(x), Inches(y), Inches(w), Inches(h),
        chart_data,
    ).chart

    chart.has_title = True
    chart.chart_title.text_frame.text = title
    for run in chart.chart_title.text_frame.paragraphs[0].runs:
        run.font.size = Pt(11)
        run.font.bold = True

    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False
    chart.legend.font.size = Pt(9)

    plot = chart.plots[0]
    plot.has_data_labels = True
    labels_cfg = plot.data_labels
    labels_cfg.show_percentage = True
    labels_cfg.show_value = False
    labels_cfg.number_format = "0%"
    labels_cfg.number_format_is_linked = False
    labels_cfg.font.size = Pt(11)
    labels_cfg.font.bold = True
    labels_cfg.font.color.rgb = WHITE

    for index, color in enumerate(colors):
        point = plot.series[0].points[index]
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = color


def add_category_chart(slide, kind, title, labels, series,
                       x, y, w, h, number_format="0.00",
                       low_sample=None, max_floor=None):
    """
    Native PowerPoint line / bar chart.

    series      list of (name, values, RGBColor)
    low_sample  list of bools; True gives a hollow diamond marker (line only)
    max_floor   fix the axis maximum at this value when all data fits below it
    """
    chart_data = CategoryChartData()
    chart_data.categories = labels

    for name, values, _color in series:
        chart_data.add_series(name, values)

    chart_type = (
        XL_CHART_TYPE.LINE_MARKERS if kind == "line"
        else XL_CHART_TYPE.COLUMN_CLUSTERED
    )

    chart = slide.shapes.add_chart(
        chart_type, Inches(x), Inches(y), Inches(w), Inches(h), chart_data,
    ).chart

    chart.has_title = True
    chart.chart_title.text_frame.text = title
    for run in chart.chart_title.text_frame.paragraphs[0].runs:
        run.font.size = Pt(11)
        run.font.bold = True

    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False
    chart.legend.font.size = Pt(9)

    value_axis = chart.value_axis
    value_axis.minimum_scale = 0
    value_axis.has_major_gridlines = True
    value_axis.tick_labels.font.size = Pt(9)
    chart.category_axis.tick_labels.font.size = Pt(9)

    all_values = [
        v for _n, values, _c in series for v in values if v is not None
    ]
    if max_floor and (not all_values or max(all_values) <= max_floor):
        value_axis.maximum_scale = max_floor

    plot = chart.plots[0]
    plot.has_data_labels = True
    labels_cfg = plot.data_labels
    labels_cfg.show_value = True
    labels_cfg.number_format = number_format
    labels_cfg.number_format_is_linked = False
    labels_cfg.font.size = Pt(8)
    labels_cfg.position = (
        XL_LABEL_POSITION.ABOVE if kind == "line"
        else XL_LABEL_POSITION.OUTSIDE_END
    )

    for chart_series, (_name, values, color) in zip(plot.series, series):
        if kind == "line":
            chart_series.smooth = False
            chart_series.format.line.color.rgb = color
            chart_series.marker.style = XL_MARKER_STYLE.CIRCLE
            chart_series.marker.size = 8
            chart_series.marker.format.fill.solid()
            chart_series.marker.format.fill.fore_color.rgb = color
            chart_series.marker.format.line.color.rgb = color

            # Hollow diamond for periods with too few matches
            for index, low in enumerate(low_sample or []):
                if not low or index >= len(values) or values[index] is None:
                    continue

                marker = chart_series.points[index].marker
                marker.style = XL_MARKER_STYLE.DIAMOND
                marker.size = 9
                marker.format.fill.solid()
                marker.format.fill.fore_color.rgb = WHITE
                marker.format.line.color.rgb = color
        else:
            chart_series.format.fill.solid()
            chart_series.format.fill.fore_color.rgb = color


# ----------------------------------------------------------------------
# SECTION BUILDERS (one per block of analysis_detail.html)
# ----------------------------------------------------------------------

def add_cover_slide(prs, run, analysis):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_background(slide, NAVY)

    add_text(
        slide, "AZAM FC",
        0.8, 1.15, 11.7, 0.5,
        size=20, color=LIGHT_BLUE, bold=True,
        align=PP_ALIGN.CENTER,
    )

    add_text(
        slide, "FOOTBALL PERFORMANCE",
        0.8, 2.2, 11.7, 0.65,
        size=30, color=WHITE, bold=True,
        align=PP_ALIGN.CENTER,
    )

    add_text(
        slide, "ANALYSIS REPORT",
        0.8, 2.95, 11.7, 0.55,
        size=26, color=LIGHT_BLUE, bold=True,
        align=PP_ALIGN.CENTER,
    )

    add_text(
        slide,
        analysis.get("name", run.analysis.name),
        1.0, 4.05, 11.3, 0.55,
        size=19, color=WHITE,
        align=PP_ALIGN.CENTER,
    )

    generated = (
        run.generated_at.strftime("%d %B %Y")
        if run.generated_at else "-"
    )

    add_text(
        slide, f"Generated: {generated}",
        1.0, 5.05, 11.3, 0.3,
        size=12, color=LIGHT_BLUE,
        align=PP_ALIGN.CENTER,
    )


def add_executive_summary(prs, report):
    analysis = report.get("analysis", {})
    periods = report.get("periods", [])
    teams = report.get("teams", [])
    results = report.get("results", [])

    slide = new_slide(prs, "Executive Summary", analysis.get("name"))

    total_played = sum(item.get("played", 0) for item in results)
    total_wins = sum(item.get("won", 0) for item in results)
    total_goals = sum(item.get("goals_for", 0) for item in results)
    total_points = sum(item.get("points", 0) for item in results)

    metrics = [
        ("Teams", len(teams), BLUE),
        ("Periods", len(periods), BLUE),
        ("Match Entries", total_played, BLUE),
        ("Wins", total_wins, DARK_GREEN),
        ("Goals Scored", total_goals, BLUE),
        ("Points", total_points, BLUE),
    ]

    for index, (title, value, color) in enumerate(metrics):
        x = 0.65 + (index % 3) * 4.2
        y = 1.45 + (index // 3) * 1.65
        add_metric_card(slide, x, y, title, str(value), color)

    add_text(
        slide, "Selected Teams",
        0.7, 5.15, 3, 0.3,
        size=13, color=NAVY, bold=True,
    )

    add_text(
        slide,
        ", ".join(
            f'{team.get("name", "")} ({team.get("age_group")})'
            if team.get("age_group")
            else team.get("name", "")
            for team in teams
        ) or "No teams selected",
        0.7, 5.55, 11.8, 0.55,
        size=12, color=DARK,
    )


def add_games_summary_slides(prs, report):
    """GAMES SUMMARY: one table + pie chart per period."""
    games_summary = report.get("games_summary", [])

    if not games_summary:
        slide = new_slide(prs, "Games Summary \u2013 All Teams")
        add_empty_message(
            slide,
            "No finished matches found for the selected teams and periods.",
        )
        return

    for period in games_summary:
        subtitle = (
            f"{period.get('period_name', '-')}  |  "
            f"{fmt_date(period.get('start_date'))} \u2013 "
            f"{fmt_date(period.get('end_date'))}"
        )

        slide = new_slide(prs, "Games Summary \u2013 All Teams", subtitle)

        teams = period.get("teams", [])
        totals = period.get("totals", {})

        headers = [""]
        for team in teams:
            label = team.get("label", "-")
            if team.get("subtitle"):
                label = f"{label}\n{team['subtitle']}"
            headers.append(label)
        headers.append("TOTAL")

        rows = [
            ["GAMES"] + [t.get("played", 0) for t in teams]
            + [totals.get("played", 0)],
            ["WIN"] + [t.get("won", 0) for t in teams]
            + [totals.get("won", 0)],
            ["DRAW"] + [t.get("drawn", 0) for t in teams]
            + [totals.get("drawn", 0)],
            ["LOSE"] + [t.get("lost", 0) for t in teams]
            + [totals.get("lost", 0)],
        ]

        add_table(
            slide, headers, rows,
            x=0.45, y=1.6, w=7.9,
            row_height=0.8, font_size=11,
            row_colors=[LIGHT_GREY, GREEN, YELLOW, RED],
            col_widths=[1.2] + [1.0] * len(teams) + [1.2],
            header_color=SKY_BLUE,
            bold_first_col=True,
        )

        if totals.get("played"):
            add_pie_chart(
                slide,
                period.get("pie", {}),
                f"Results ({totals.get('played')} games)",
                8.6, 1.3, 4.3, 5.4,
            )
        else:
            add_text(
                slide, "No games to chart.",
                8.6, 3.5, 4.3, 0.5,
                size=12, color=GREY, align=PP_ALIGN.CENTER,
            )


def add_team_performance_slides(prs, results):
    """TEAM PERFORMANCE SUMMARY table."""
    rows = [
        [
            item.get("period_name"),
            get_team_label(item),
            item.get("played", 0),
            item.get("won", 0),
            item.get("drawn", 0),
            item.get("lost", 0),
            item.get("goals_for", 0),
            item.get("goals_against", 0),
            item.get("goal_difference", 0),
            item.get("points", 0),
            fmt(item.get("win_percentage", 0), "%"),
            item.get("shots", 0),
            fmt(item.get("pass_accuracy", 0), "%"),
        ]
        for item in results
    ]

    add_paged_table(
        prs,
        "Team Performance Summary",
        ["Period", "Team", "P", "W", "D", "L", "GF", "GA", "GD",
         "Pts", "Win %", "Shots", "Pass %"],
        rows,
        rows_per_slide=10,
        row_height=0.45,
        font_size=9,
        col_widths=[2.2, 2.6, 0.6, 0.6, 0.6, 0.6, 0.7, 0.7, 0.7,
                    0.7, 0.9, 0.8, 0.9],
        left_align_cols=(0, 1),
        empty_message="No team match results found for the selected periods.",
    )


def add_squad_photo_slides(prs, report):
    """SQUAD PHOTO (first photo only unless SHOW_ALL_SQUAD_PHOTOS)."""
    added = 0

    for photo in report.get("squad_photos", []):
        photo_bytes = load_photo_bytes(photo)

        if not photo_bytes:
            continue

        subtitle = (
            f"{photo.get('team_name', '-')}  |  "
            f"{photo.get('period_name', '-')}  |  "
            f"Photo date: {fmt_date(photo.get('photo_date'))}"
        )

        slide = new_slide(prs, "Squad Photo", subtitle)

        with PILImage.open(BytesIO(photo_bytes)) as image:
            image_width, image_height = image.size

        max_width = 11.9
        max_height = 5.1

        ratio = min(max_width / image_width, max_height / image_height)
        display_width = image_width * ratio
        display_height = image_height * ratio

        x = (13.333 - display_width) / 2
        y = 1.05 + (max_height - display_height) / 2

        slide.shapes.add_picture(
            BytesIO(photo_bytes),
            Inches(x), Inches(y),
            width=Inches(display_width),
            height=Inches(display_height),
        )

        caption_parts = []
        if photo.get("label"):
            caption_parts.append(photo["label"])
        if photo.get("notes"):
            caption_parts.append(photo["notes"])

        if caption_parts:
            add_text(
                slide, " \u2013 ".join(caption_parts),
                0.55, 6.25, 12.2, 0.8,
                size=11, color=DARK, align=PP_ALIGN.CENTER,
            )

        added += 1

        if not SHOW_ALL_SQUAD_PHOTOS:
            break

    return added


def add_match_results_slides(prs, results):
    """TEAM MATCH RESULTS: one table per team and period."""
    if not results:
        slide = new_slide(prs, "Team Match Results")
        add_empty_message(slide, "No match results available.")
        return

    for item in results:
        rows, colors = [], []

        for match in item.get("match_results", []):
            rows.append([
                match.get("date", "-"),
                match.get("home_team", "-"),
                f'{match.get("home_score", 0)} - {match.get("away_score", 0)}',
                match.get("result", "-"),
                match.get("away_team", "-"),
            ])
            colors.append(
                RESULT_COLOR_MAP.get(match.get("result_color"), WHITE)
            )

        add_paged_table(
            prs,
            "Team Match Results",
            ["Date", "Home Team", "Score", "Result", "Away Team"],
            rows,
            subtitle=f"{get_team_label(item)}  |  {item.get('period_name', '-')}",
            rows_per_slide=11,
            row_height=0.42,
            font_size=10,
            row_colors=colors,
            col_widths=[1.6, 3.4, 1.2, 1.2, 3.4],
            empty_message=(
                "No finished matches found for this team during this period."
            ),
        )


def add_deep_analysis_slides(prs, deep_analysis):
    """PROGRESS ANALYSIS (PER-GAME BASIS)."""
    title = "Progress Analysis (Per-Game Basis)"
    deep_analysis = deep_analysis or {}
    settings = deep_analysis.get("settings") or {}
    teams = deep_analysis.get("teams") or []

    # Intro slide: the explanatory note shown above the tables
    slide = new_slide(prs, title)

    note = settings.get("note", "")
    min_sample = settings.get("min_sample")

    add_text(slide, note or "Per-game analysis.", 0.8, 1.4, 11.7, 1.6,
             size=14, color=DARK)

    if min_sample is not None:
        add_text(
            slide,
            f"Periods with fewer than {min_sample} matches are flagged "
            f"as low confidence.",
            0.8, 3.2, 11.7, 0.6, size=14, color=DARK,
        )

    add_text(
        slide,
        "Pts % won = share of available points actually won.  "
        "Pts % expected = share of points a team with this goal record "
        "would normally win (indicator only).",
        0.8, 4.1, 11.7, 1.0, size=12, color=GREY,
    )

    if not teams:
        add_empty_message(slide, "No analysis available.", y=5.5)
        return

    headers = [
        "Period", "P", "Pts/G", "GF/G", "GA/G", "GD/G", "Win %",
        "Pts % won", "Pts % expected", "Clean sheets %", "Rank",
    ]

    for team in teams:
        team_label = get_team_label(team)

        # ---- per-game table (periods + season to date)
        rows, colors = [], []

        for p in team.get("periods", []):
            low = p.get("low_sample")
            name = p.get("period_name", "-")

            teams_in_period = p.get("teams_in_period") or 0
            rank = (
                f"{p.get('rank_in_period')}/{teams_in_period}"
                if teams_in_period > 1 else "-"
            )

            rows.append([
                f"{name} (Low sample)" if low else name,
                p.get("played"),
                p.get("points_per_game"),
                p.get("goals_for_per_game"),
                p.get("goals_against_per_game"),
                p.get("goal_difference_per_game"),
                fmt(p.get("win_percentage"), "%"),
                fmt(p.get("points_percentage"), "%"),
                fmt(p.get("expected_points_percentage"), "%"),
                fmt(p.get("clean_sheet_percentage"), "%"),
                rank,
            ])
            colors.append(MID_GREY if low else None)

        cum = team.get("cumulative") or {}
        rows.append([
            "Season to date",
            cum.get("played"),
            cum.get("points_per_game"),
            cum.get("goals_for_per_game"),
            cum.get("goals_against_per_game"),
            cum.get("goal_difference_per_game"),
            fmt(cum.get("win_percentage"), "%"),
            fmt(cum.get("points_percentage"), "%"),
            fmt(cum.get("expected_points_percentage"), "%"),
            fmt(cum.get("clean_sheet_percentage"), "%"),
            "-",
        ])
        colors.append(LIGHT_BLUE)

        add_paged_table(
            prs, title, headers, rows,
            subtitle=team_label,
            rows_per_slide=9,
            row_height=0.5,
            font_size=9,
            row_colors=colors,
            col_widths=[3.0, 0.6, 0.8, 0.8, 0.8, 0.8, 0.9, 1.0, 1.2, 1.2, 0.8],
            left_align_cols=(0,),
        )

        # ---- trend badges (period vs previous period)
        trend_rows, trend_colors = [], []

        for comp in team.get("comparisons", []):
            label = (
                f"{comp.get('period_name', '-')} vs "
                f"{comp.get('previous_period_name', '-')}"
            )
            if not comp.get("reliable", True):
                label += " (Low-confidence comparison)"

            for c in comp.get("metrics", []):
                trend_rows.append([
                    label,
                    c.get("label"),
                    c.get("previous"),
                    c.get("current"),
                    fmt(c.get("status")),
                ])
                trend_colors.append(
                    STATUS_COLOR_MAP.get(c.get("status"), LIGHT_GREY)
                )

        if trend_rows:
            add_paged_table(
                prs, "Period Trends", 
                ["Comparison", "Metric", "Previous", "Current", "Status"],
                trend_rows,
                subtitle=team_label,
                rows_per_slide=11,
                row_height=0.42,
                font_size=9,
                row_colors=trend_colors,
                col_widths=[4.2, 2.6, 1.3, 1.3, 1.6],
                left_align_cols=(0, 1),
            )

        # ---- written findings
        finding_rows, finding_colors = [], []

        for f in team.get("findings", []):
            finding_rows.append([f.get("category"), f.get("message")])
            finding_colors.append(
                SEVERITY_COLOR_MAP.get(f.get("severity"), LIGHT_GREY)
            )

        if finding_rows:
            add_paged_table(
                prs, "Key Findings",
                ["Category", "Finding"],
                finding_rows,
                subtitle=team_label,
                rows_per_slide=7,
                row_height=0.7,
                font_size=10,
                row_colors=finding_colors,
                col_widths=[2.2, 10.2],
                left_align_cols=(0, 1),
            )

    # ---- league movers
    league = deep_analysis.get("league") or {}

    slide = new_slide(prs, "League Movers (Points per Game)")

    for x, heading, key, color in [
        (0.45, "Most improved (pts/game)", "most_improved", DARK_GREEN),
        (6.85, "Biggest decline (pts/game)", "biggest_decline", DARK_RED),
    ]:
        add_text(slide, heading, x, 1.1, 6.0, 0.35,
                 size=15, color=color, bold=True)

        movers = league.get(key) or []

        if movers:
            add_table(
                slide,
                ["Team", "Previous", "Current", "Change"],
                [
                    [
                        m.get("team_name"),
                        m.get("previous"),
                        m.get("current"),
                        fmt_change(m.get("change")),
                    ]
                    for m in movers
                ],
                x=x, y=1.6, w=6.0,
                row_height=0.42, font_size=10,
                col_widths=[3, 1, 1, 1],
                left_align_cols=(0,),
            )
        else:
            add_text(slide, "None", x, 1.6, 6.0, 0.4,
                     size=12, color=GREY)


def add_player_performance_slides(prs, player_analysis):
    """PLAYER PERFORMANCE ANALYSIS."""
    title = "Player Performance Analysis"

    if not player_analysis:
        slide = new_slide(prs, title)
        add_empty_message(slide, "No player analysis available.")
        return

    headers = [
        "Player", "Apps", "Starts", "Sub Apps", "Minutes", "Avg Minutes",
        "Goals", "Assists", "Pre-assists", "Contributions",
    ]

    for period in player_analysis:
        period_name = period.get("period_name", "-")
        teams = period.get("teams", [])

        if not teams:
            slide = new_slide(prs, title, period_name)
            add_empty_message(slide, "No teams available for this period.")
            continue

        for team in teams:
            rows = [
                [
                    p.get("player_name", "-"),
                    p.get("appearances", 0),
                    p.get("starts", 0),
                    p.get("substitute_appearances", 0),
                    p.get("minutes", 0),
                    p.get("average_minutes_per_appearance", 0),
                    p.get("goals", 0),
                    p.get("assists", 0),
                    p.get("pre_assists", 0),
                    p.get("goal_contributions", 0),
                ]
                for p in team.get("players", [])
            ]

            add_paged_table(
                prs, title, headers, rows,
                subtitle=f"{period_name}  |  {team.get('team_name', '-')}",
                rows_per_slide=10,
                row_height=0.45,
                font_size=9,
                col_widths=[3.2, 0.8, 0.8, 0.9, 1.0, 1.1, 0.8, 0.9, 1.1, 1.3],
                left_align_cols=(0,),
                empty_message="No player data available.",
            )


def add_technical_analysis_slides(prs, technical_analysis):
    """TECHNICAL ANALYSIS: shooting, goalkeeper and discipline."""
    title = "Technical Analysis"

    if not technical_analysis:
        slide = new_slide(prs, title)
        add_empty_message(slide, "No technical analysis available.")
        return

    for period in technical_analysis:
        period_name = period.get("period_name", "-")
        teams = period.get("teams", [])

        if not teams:
            slide = new_slide(prs, title, period_name)
            add_empty_message(slide, "No teams available.")
            continue

        for team in teams:
            team_name = team.get("team_name", "-")
            subtitle = (
                f"{period_name}  |  {team_name}  |  "
                f"Matches played: {team.get('matches_played', 0)}"
            )

            shooting = team.get("shooting") or {}
            goalkeeping = team.get("goalkeeping") or {}
            discipline = team.get("discipline") or {}

            # ---------------- SHOOTING ANALYSIS + BREAKDOWNS
            summary_row = [[
                shooting.get("shots", 0),
                shooting.get("shots_on_target", 0),
                shooting.get("goals", 0),
                shooting.get("saved", 0),
                shooting.get("blocked", 0),
                shooting.get("off_target", 0),
                shooting.get("player_errors", 0),
                fmt(shooting.get("shooting_accuracy", 0), "%"),
                fmt(shooting.get("conversion_rate", 0), "%"),
            ]]

            breakdowns = [
                ("Shot Outcomes", shooting.get("outcomes") or []),
                ("Delivery Types", shooting.get("delivery_types") or []),
                ("Body Parts", shooting.get("body_parts") or []),
                ("Shot Locations", shooting.get("locations") or []),
            ]

            offset = 0
            page = 0

            while True:
                limit = 10 if page == 0 else 14

                slide = new_slide(
                    prs,
                    "Shooting Analysis" if page == 0
                    else "Shooting Analysis (Continued)",
                    subtitle,
                )

                if page == 0:
                    add_table(
                        slide,
                        ["Shots", "On Target", "Goals", "Saved", "Blocked",
                         "Off Target", "Player Errors", "Accuracy",
                         "Conversion"],
                        summary_row,
                        x=0.45, y=1.2, w=12.4,
                        row_height=0.5, font_size=10,
                    )
                    table_y = 2.55
                else:
                    table_y = 1.3

                for index, (heading, items) in enumerate(breakdowns):
                    chunk = items[offset:offset + limit]

                    if not chunk and (page > 0 or items):
                        continue

                    rows = (
                        [[i.get("name", "-"), i.get("count", 0)]
                         for i in chunk]
                        or [["No data", "-"]]
                    )

                    add_table(
                        slide, [heading, "Count"], rows,
                        x=0.45 + index * 3.15, y=table_y, w=2.95,
                        row_height=0.33, font_size=9,
                        col_widths=[3, 1], left_align_cols=(0,),
                    )

                offset += limit
                page += 1

                if not any(len(items) > offset for _h, items in breakdowns):
                    break

            # ---------------- GOALKEEPER ANALYSIS
            goalkeeper_rows = [
                [
                    p.get("player_name", "-"),
                    p.get("matches_played", 0),
                    p.get("starts", 0),
                    p.get("substitute_appearances", 0),
                    p.get("minutes", 0),
                    p.get("average_minutes", 0),
                    p.get("clean_sheets", 0),
                    fmt(p.get("clean_sheet_percentage", 0), "%"),
                    p.get("team_goals_conceded", 0),
                ]
                for p in goalkeeping.get("goalkeepers", [])
            ]

            add_paged_table(
                prs, "Goalkeeper Analysis",
                ["Goalkeeper", "Apps", "Starts", "Sub Apps", "Minutes",
                 "Avg Minutes", "Clean Sheets", "Clean Sheet %",
                 "Team Goals Conceded*"],
                goalkeeper_rows,
                subtitle=subtitle,
                rows_per_slide=8,
                row_height=0.5,
                font_size=9,
                col_widths=[3.0, 0.8, 0.8, 0.9, 1.0, 1.1, 1.1, 1.2, 1.5],
                left_align_cols=(0,),
                footnote=(
                    "*Team goals conceded in matches where the goalkeeper "
                    "appeared. This is not an individually attributed "
                    "goalkeeper statistic."
                ),
                empty_message="No goalkeeper data available.",
            )

            # ---------------- DISCIPLINE ANALYSIS
            slide = new_slide(prs, "Discipline Analysis", subtitle)

            cards = [
                ("Fouls Committed", discipline.get("fouls_committed", 0), BLUE),
                ("Fouls Won", discipline.get("fouls_won", 0), BLUE),
                ("No Card", discipline.get("no_card_fouls", 0), BLUE),
                ("Yellow Cards", discipline.get("yellow_cards", 0), AMBER),
                ("Red Cards", discipline.get("red_cards", 0), DARK_RED),
                ("Total Cards", discipline.get("total_cards", 0), BLUE),
            ]

            for index, (card_title, value, color) in enumerate(cards):
                add_metric_card(
                    slide,
                    0.65 + (index % 3) * 4.2,
                    1.6 + (index // 3) * 1.65,
                    card_title, str(value), color,
                )


def add_performance_trend_slides(prs, report):
    """PERFORMANCE TRENDS: the four per-game charts for each team."""
    team_charts = report.get("team_charts", [])
    min_sample = (
        (report.get("deep_analysis") or {}).get("settings") or {}
    ).get("min_sample")

    if not team_charts:
        slide = new_slide(prs, "Performance Trends")
        add_empty_message(
            slide, "No chart data available for the selected teams and periods."
        )
        return

    for chart in team_charts:
        labels = chart.get("labels", [])
        low = chart.get("low_sample", [])

        subtitle = chart.get("age_group") or ""
        if min_sample is not None:
            subtitle += (
                f"{'  |  ' if subtitle else ''}"
                f"Charts use per-game values. Hollow diamond = fewer than "
                f"{min_sample} matches (low confidence)."
            )

        slide = new_slide(
            prs,
            f"Performance Trends \u2013 {chart.get('team_name', '-')}",
            subtitle,
        )

        w, h = 6.1, 2.95
        left, right = 0.4, 6.85
        top, bottom = 1.0, 4.05

        add_category_chart(
            slide, "line", "Points per Game", labels,
            [("Points per game", chart.get("points_per_game", []), BLUE)],
            left, top, w, h, "0.00", low_sample=low, max_floor=3,
        )

        add_category_chart(
            slide, "bar", "Goals Scored vs Conceded per Game", labels,
            [
                ("Goals scored per game",
                 chart.get("goals_for_per_game", []), BLUE),
                ("Goals conceded per game",
                 chart.get("goals_against_per_game", []), CHART_RED),
            ],
            right, top, w, h, "0.00",
        )

        add_category_chart(
            slide, "line", "Shooting Accuracy (%)", labels,
            [("Shooting accuracy (%)",
              chart.get("shooting_accuracy", []), BLUE)],
            left, bottom, w, h, '0.0"%"', low_sample=low,
        )

        add_category_chart(
            slide, "line", "Passing Accuracy (%)", labels,
            [("Passing accuracy (%)",
              chart.get("pass_accuracy", []), BLUE)],
            right, bottom, w, h, '0.0"%"', low_sample=low,
        )


def add_insight_slides(prs, insights):
    """FOOTBALL PERFORMANCE INSIGHTS."""
    rows = []

    for item in insights:
        for insight in item.get("insights", []):
            rows.append([
                item.get("team_name"),
                item.get("period_name"),
                insight.get("category"),
                insight.get("message"),
            ])

    add_paged_table(
        prs, "Football Performance Insights",
        ["Team", "Period", "Category", "Observation"],
        rows,
        rows_per_slide=7,
        row_height=0.65,
        font_size=9,
        col_widths=[2.0, 2.0, 1.8, 6.6],
        left_align_cols=(0, 1, 2, 3),
        empty_message="No performance insights available.",
    )


def add_period_comparison_slides(prs, comparisons):
    """PERIOD COMPARISON (hidden in the web page; optional here)."""
    rows = []

    for item in comparisons:
        for metric, change in (item.get("changes") or {}).items():
            if change is None:
                continue

            rows.append([
                item.get("team_name"),
                item.get("period_name"),
                metric.replace("_", " ").title(),
                change,
            ])

    add_paged_table(
        prs, "Period Comparison",
        ["Team", "Period", "Metric", "Change"],
        rows,
        rows_per_slide=10,
        row_height=0.43,
        font_size=9,
        empty_message="No period comparisons available.",
    )


# ----------------------------------------------------------------------
# MAIN ENTRY POINT
# ----------------------------------------------------------------------

def export_analysis_pptx(run):
    report = run.results_snapshot or {}

    analysis = report.get("analysis", {})
    results = report.get("results", [])

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # Same order as analysis_detail.html
    add_cover_slide(prs, run, analysis)
    add_executive_summary(prs, report)
    add_games_summary_slides(prs, report)
    add_team_performance_slides(prs, results)
    add_squad_photo_slides(prs, report)
    add_match_results_slides(prs, results)
    add_deep_analysis_slides(prs, report.get("deep_analysis"))
    add_player_performance_slides(prs, report.get("player_analysis", []))
    add_technical_analysis_slides(prs, report.get("technical_analysis", []))

    if INCLUDE_PERIOD_COMPARISON:
        add_period_comparison_slides(prs, report.get("comparisons", []))

    add_performance_trend_slides(prs, report)
    add_insight_slides(prs, report.get("insights", []))

    # SAVE PRESENTATION
    buffer = BytesIO()
    prs.save(buffer)
    buffer.seek(0)

    filename = f"performance_analysis_{run.id}.pptx"

    response = HttpResponse(
        buffer.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "presentationml.presentation"
        ),
    )
    response["Content-Disposition"] = (
        f'attachment; filename="{filename}"'
    )

    return response
