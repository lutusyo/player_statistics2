from io import BytesIO

from django.http import HttpResponse

from PIL import Image as PILImage
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt
from django.core.files.storage import default_storage

from .export_helpers import (
    BLUE_HEX,
    LEAGUE_NOTE,
    LOW_SAMPLE_HEX,
    ROW_LABEL_HEX,
    SEVERITY_HEX,
    TOTAL_ROW_HEX,
    chart_specs,
    chunked,
    deep_teams,
    findings_table,
    games_summary_periods,
    games_summary_table,
    get_squad_photo_bytes,
    get_team_label,
    league_periods,
    league_table_caption,
    league_table_rows,
    league_movers_table,
    min_sample,
    period_caption,
    pie_slices,
    progress_table,
    trend_table,
)

NAVY = RGBColor(23, 54, 93)
BLUE = RGBColor(68, 114, 196)
LIGHT_BLUE = RGBColor(217, 234, 247)
WHITE = RGBColor(255, 255, 255)
DARK = RGBColor(45, 45, 45)
GREY = RGBColor(110, 110, 110)
LIGHT_GREY = RGBColor(243, 245, 247)

GREEN = RGBColor(198, 239, 206)
RED = RGBColor(255, 199, 206)
YELLOW = RGBColor(255, 235, 156)

SLIDE_W = 13.333


def rgb(hex_value):
    return RGBColor.from_string(hex_value)


# --------------------------------------------------------- basic shapes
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
        MSO_SHAPE.RECTANGLE, 0, 0, Inches(SLIDE_W), Inches(0.85)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = NAVY
    shape.line.fill.background()

    add_text(slide, title, 1.0, 0.12, 11.7, 0.4,
            size=22, color=WHITE, bold=True)

    if subtitle:
        add_text(slide, subtitle, 1.0, 0.53, 11.7, 0.25,
                size=10, color=LIGHT_BLUE)


def add_footer(slide, page):
    add_text(
        slide, f"Football Performance Analysis  |  {page}",
        0.55, 7.18, 12.2, 0.2, size=8, color=GREY,
    )


def new_slide(prs, title, subtitle=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_background(slide)
    add_header(slide, title, subtitle)
    add_footer(slide, len(prs.slides))
    return slide


def add_empty_message(slide, message, y=2.0):
    add_text(slide, message, 0.8, y, 11.7, 0.6,
             size=13, color=GREY, align=PP_ALIGN.CENTER)


def add_note(slide, text, y=6.8, size=8):
    add_text(slide, text, 0.55, y, 12.2, 0.35, size=size, color=GREY)



def get_team_logo_bytes(report):
    logo_path = report.get("team_logo_path")

    if not logo_path or not default_storage.exists(logo_path):
        return None

    with default_storage.open(logo_path, "rb") as logo_file:
        raw_bytes = logo_file.read()

    # Convert to PNG so PowerPoint can handle the image reliably.
    with PILImage.open(BytesIO(raw_bytes)) as image:
        output = BytesIO()
        image.convert("RGBA").save(output, format="PNG")

    return output.getvalue()


def add_logo_to_all_slides(prs, logo_bytes):
    if not logo_bytes:
        return

    with PILImage.open(BytesIO(logo_bytes)) as image:
        image_width, image_height = image.size

    for index, slide in enumerate(prs.slides):
        is_cover = index == 0

        max_width = 0.95 if is_cover else 0.55
        max_height = 0.95 if is_cover else 0.55

        ratio = min(
            max_width / image_width,
            max_height / image_height,
        )

        display_width = image_width * ratio
        display_height = image_height * ratio

        x = 0.4 if is_cover else 0.18
        y = 0.3 if is_cover else 0.15

        slide.shapes.add_picture(
            BytesIO(logo_bytes),
            Inches(x),
            Inches(y),
            width=Inches(display_width),
            height=Inches(display_height),
        )


def add_table(slide, headers, rows, x=0.55, y=1.35, w=12.2,
              row_height=0.38, font_size=9, row_colors=None,
              col_widths=None, header_color=NAVY, left_cols=(),
              bold_rows=()):
    """
    row_colors: list of RGBColor / None, one per data row.
    col_widths: relative widths (scaled to w). left_cols: left-aligned columns.
    bold_rows: 1-based data-row numbers printed in bold.
    """
    if not headers:
        return None

    row_count = max(len(rows), 1) + 1

    table = slide.shapes.add_table(
        row_count, len(headers),
        Inches(x), Inches(y), Inches(w), Inches(row_height * row_count),
    ).table

    if col_widths:
        total = float(sum(col_widths))
        for column, width in zip(table.columns, col_widths):
            column.width = Inches(w * width / total)
    else:
        for column in table.columns:
            column.width = Inches(w / len(headers))

    for col, header in enumerate(headers):
        cell = table.cell(0, col)
        cell.text = str(header)
        cell.fill.solid()
        cell.fill.fore_color.rgb = header_color
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE

        for paragraph in cell.text_frame.paragraphs:
            paragraph.alignment = PP_ALIGN.CENTER
            for run in paragraph.runs:
                run.font.name = "Arial"
                run.font.size = Pt(font_size)
                run.font.bold = True
                run.font.color.rgb = WHITE

    for row_index, row in enumerate(rows, start=1):
        custom = (
            row_colors[row_index - 1]
            if row_colors and row_index <= len(row_colors) else None
        )

        for col_index, value in enumerate(row):
            cell = table.cell(row_index, col_index)
            cell.text = str(value if value is not None else "-")
            cell.fill.solid()
            cell.fill.fore_color.rgb = custom or (
                WHITE if row_index % 2 else LIGHT_GREY
            )
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE

            for paragraph in cell.text_frame.paragraphs:
                paragraph.alignment = (
                    PP_ALIGN.LEFT if col_index in left_cols else PP_ALIGN.CENTER
                )
                for run in paragraph.runs:
                    run.font.name = "Arial"
                    run.font.size = Pt(font_size)
                    run.font.bold = row_index in bold_rows
                    run.font.color.rgb = DARK

    return table


def add_metric_card(slide, x, y, title, value, color=BLUE):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(x), Inches(y), Inches(2.8), Inches(1.15),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = LIGHT_BLUE
    shape.line.color.rgb = LIGHT_BLUE

    add_text(slide, title, x + 0.12, y + 0.15, 2.55, 0.25,
             size=10, color=GREY, bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, value, x + 0.12, y + 0.48, 2.55, 0.42,
             size=22, color=color, bold=True, align=PP_ALIGN.CENTER)


def add_finding_box(slide, finding_hex, text, y, height=0.52):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.55), Inches(y),
        Inches(12.2), Inches(height),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(finding_hex)
    shape.line.fill.background()

    frame = shape.text_frame
    frame.word_wrap = True
    frame.margin_left = Inches(0.12)
    frame.margin_right = Inches(0.12)
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE

    paragraph = frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.LEFT
    run = paragraph.add_run()
    run.text = text
    run.font.name = "Arial"
    run.font.size = Pt(10)
    run.font.color.rgb = DARK


# ------------------------------------------------------- native charts
def add_pie_chart(slide, period, x, y, w, h):
    """Win / Draw / Lose pie (green / yellow / red) with percentages."""
    slices = pie_slices(period)

    if not sum(s["value"] for s in slices):
        add_empty_message(slide, "No games to chart.", y=y + h / 2 - 0.3)
        return

    chart_data = CategoryChartData()
    chart_data.categories = [
        f"{s['label']} - {s['pct']}% ({s['value']})" for s in slices
    ]
    chart_data.add_series("Results", [s["value"] for s in slices])

    chart = slide.shapes.add_chart(
        XL_CHART_TYPE.PIE, Inches(x), Inches(y), Inches(w), Inches(h),
        chart_data,
    ).chart

    chart.has_title = True
    chart.chart_title.text_frame.text = (
        f"Results ({sum(s['value'] for s in slices)} games)"
    )
    title_run = chart.chart_title.text_frame.paragraphs[0].runs[0]
    title_run.font.size = Pt(12)
    title_run.font.bold = True

    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False
    chart.legend.font.size = Pt(10)

    series = chart.plots[0].series[0]

    for index, s in enumerate(slices):
        point = series.points[index]
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = rgb(s["hex"])

        label = point.data_label
        label.position = XL_LABEL_POSITION.OUTSIDE_END
        label.text_frame.text = f"{s['pct']}%" if s["pct"] >= 4 else ""
        for paragraph in label.text_frame.paragraphs:
            for run in paragraph.runs:
                run.font.size = Pt(12)
                run.font.bold = True


def add_metric_chart(slide, spec, x, y, w, h):
    """Line (markers) or clustered column chart from a chart spec."""
    is_bar = spec["kind"] == "bar"

    chart_data = CategoryChartData()
    chart_data.categories = spec["labels"]
    for name, values, _ in spec["series"]:
        chart_data.add_series(name, list(values))

    chart = slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED if is_bar else XL_CHART_TYPE.LINE_MARKERS,
        Inches(x), Inches(y), Inches(w), Inches(h), chart_data,
    ).chart

    chart.has_title = True
    chart.chart_title.text_frame.text = spec["title"]
    title_run = chart.chart_title.text_frame.paragraphs[0].runs[0]
    title_run.font.size = Pt(11)
    title_run.font.bold = True

    chart.has_legend = is_bar
    if is_bar:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(8)

    value_axis = chart.value_axis
    value_axis.minimum_scale = 0
    if spec.get("y_max"):
        value_axis.maximum_scale = spec["y_max"]
    value_axis.has_major_gridlines = True
    value_axis.tick_labels.font.size = Pt(8)
    chart.category_axis.tick_labels.font.size = Pt(8)

    plot = chart.plots[0]
    plot.has_data_labels = True
    labels = plot.data_labels
    labels.number_format = "0.0#"
    labels.number_format_is_linked = False
    labels.font.size = Pt(8)
    labels.position = (
        XL_LABEL_POSITION.OUTSIDE_END if is_bar else XL_LABEL_POSITION.ABOVE
    )

    if is_bar:
        plot.gap_width = 80

    for series, (_, _, hex_value) in zip(plot.series, spec["series"]):
        if is_bar:
            series.format.fill.solid()
            series.format.fill.fore_color.rgb = rgb(hex_value)
        else:
            series.format.line.color.rgb = rgb(hex_value)
            series.format.line.width = Pt(2.25)
            series.smooth = False
            series.marker.format.fill.solid()
            series.marker.format.fill.fore_color.rgb = rgb(hex_value)


# -------------------------------------------------------------- slides
def slide_cover(prs, run, report):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_background(slide, NAVY)
    analysis = report.get("analysis", {})

    add_text(slide, "AZAM FC", 0.8, 1.15, 11.7, 0.5,
             size=20, color=LIGHT_BLUE, bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, "FOOTBALL PERFORMANCE", 0.8, 2.2, 11.7, 0.65,
             size=30, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, "ANALYSIS REPORT", 0.8, 2.95, 11.7, 0.55,
             size=26, color=LIGHT_BLUE, bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, analysis.get("name", run.analysis.name),
             1.0, 4.05, 11.3, 0.55, size=19, color=WHITE,
             align=PP_ALIGN.CENTER)

    generated = (
        run.generated_at.strftime("%d %B %Y") if run.generated_at else "-"
    )
    add_text(slide, f"Generated: {generated}", 1.0, 5.05, 11.3, 0.3,
             size=12, color=LIGHT_BLUE, align=PP_ALIGN.CENTER)


def slides_games_summary(prs, report):
    for period in games_summary_periods(report):
        headers, rows = games_summary_table(period)
        slide = new_slide(
            prs, "Games Summary",
            f"{period.get('period_name', '-')}  |  {period_caption(period)}",
        )

        column_count = len(headers)
        table = add_table(
            slide, headers, rows,
            x=0.45, y=1.55, w=8.3, row_height=0.72, font_size=13,
            col_widths=[1.3] + [1.0] * (column_count - 1),
            header_color=rgb(BLUE_HEX),
        )

        # header labels a little smaller so long names (DEVELOPMENT) fit
        longest = max(len(str(h)) for h in headers)
        for col in range(column_count):
            for paragraph in table.cell(0, col).text_frame.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(
                        10 if column_count <= 8 and longest <= 8 else 8
                    )

        for row_number, values in enumerate(rows, start=1):
            label_cell = table.cell(row_number, 0)
            total_cell = table.cell(row_number, column_count - 1)

            for paragraph in label_cell.text_frame.paragraphs:
                for run in paragraph.runs:
                    run.font.bold = True
                    run.font.size = Pt(11)
                    run.font.color.rgb = rgb(ROW_LABEL_HEX.get(values[0], "212529"))

            for paragraph in total_cell.text_frame.paragraphs:
                for run in paragraph.runs:
                    run.font.bold = True

        add_pie_chart(slide, period, 9.0, 1.4, 3.95, 4.9)


def slide_squad_photo(prs, report):
    photo_bytes = get_squad_photo_bytes(report)

    if not photo_bytes:
        return

    slide = new_slide(prs, "Squad Photo", report.get("analysis", {}).get("name"))

    with PILImage.open(BytesIO(photo_bytes)) as image:
        image_width, image_height = image.size

    ratio = min(11.9 / image_width, 5.6 / image_height)
    display_width = image_width * ratio
    display_height = image_height * ratio

    slide.shapes.add_picture(
        BytesIO(photo_bytes),
        Inches((SLIDE_W - display_width) / 2),
        Inches(1.2 + (5.6 - display_height) / 2),
        width=Inches(display_width),
        height=Inches(display_height),
    )


def slide_executive_summary(prs, report):
    teams = report.get("teams", [])
    periods = report.get("periods", [])
    results = report.get("results", [])
    analysis = report.get("analysis", {})

    slide = new_slide(prs, "Executive Summary", analysis.get("name"))

    metrics = [
        ("Teams", len(teams), BLUE),
        ("Periods", len(periods), BLUE),
        ("Match Entries", sum(i.get("played", 0) for i in results), BLUE),
        ("Wins", sum(i.get("won", 0) for i in results), BLUE),
        ("Goals Scored", sum(i.get("goals_for", 0) for i in results), BLUE),
        ("Points", sum(i.get("points", 0) for i in results), BLUE),
    ]

    for index, (title, value, color) in enumerate(metrics):
        add_metric_card(
            slide, 0.65 + (index % 3) * 4.2, 1.45 + (index // 3) * 1.65,
            title, str(value), color,
        )

    add_text(slide, "Selected Teams", 0.7, 5.15, 3, 0.3,
             size=13, color=NAVY, bold=True)
    add_text(
        slide,
        ", ".join(
            f'{t.get("name", "")} ({t.get("age_group")})'
            if t.get("age_group") else t.get("name", "")
            for t in teams
        ) or "No teams selected",
        0.7, 5.55, 11.8, 0.55, size=12, color=DARK,
    )


def slides_league(prs, report):
    periods = league_periods(report)
    drawn = False

    for period in periods:
        for table in period.get("tables") or []:
            headers, rows, hexes, bold = league_table_rows(table)
            colours = [rgb(h) if h else None for h in hexes]

            row_chunks = chunked(rows, 14) or [[]]
            colour_chunks = chunked(colours, 14) or [[]]

            for index, chunk in enumerate(row_chunks):
                drawn = True
                slide = new_slide(
                    prs,
                    "League Standings" + (" (Continued)" if index else ""),
                    f"{table.get('title', '-')}  |  {table.get('competition_type', '')}"
                    f"  |  as at {period.get('as_of_date', '-')}",
                )

                offset = index * 14
                chunk_bold = [
                    b - offset for b in bold if offset < b <= offset + 14
                ]

                add_table(
                    slide, headers, chunk,
                    x=0.55, y=1.2, w=12.2, row_height=0.34, font_size=10,
                    col_widths=[0.7, 0.8, 4.2] + [0.8] * 8,
                    left_cols=(2,),
                    row_colors=colour_chunks[index],
                    bold_rows=chunk_bold,
                )

                note_y = 1.2 + 0.34 * (len(chunk) + 1) + 0.15
                add_note(
                    slide,
                    f"{table.get('matches_counted', 0)} matches counted, last "
                    f"recorded {table.get('last_match_date', '-')}. "
                    "Highlighted rows are Azam teams (darker = selected for "
                    "this analysis). +/- = change since the previous period.",
                    y=min(note_y, 6.55),
                )

                if table.get("warning") and index == len(row_chunks) - 1:
                    add_note(slide, "Note: " + table["warning"],
                             y=min(note_y + 0.38, 6.85))

    if not drawn:
        slide = new_slide(prs, "League Standings")
        add_empty_message(
            slide,
            "No league standings in this report, or no league matches found "
            "for the selected teams.",
        )


def slides_team_performance(prs, report):
    results = report.get("results", [])

    rows = [
        [
            item.get("period_name"), get_team_label(item),
            item.get("played", 0), item.get("won", 0), item.get("drawn", 0),
            item.get("lost", 0), item.get("goals_for", 0),
            item.get("goals_against", 0), item.get("goal_difference", 0),
            item.get("points", 0), f"{item.get('win_percentage', 0)}%",
        ]
        for item in results
    ]

    chunks = chunked(rows, 12) or [[]]

    for index, chunk in enumerate(chunks):
        slide = new_slide(
            prs, "Team Performance" + (" (Continued)" if index else ""))

        if chunk:
            add_table(
                slide,
                ["Period", "Team", "P", "W", "D", "L",
                 "GF", "GA", "GD", "Pts", "Win %"],
                chunk, y=1.3, row_height=0.4, font_size=9,
                col_widths=[2.6, 2.8] + [0.8] * 9, left_cols=(0, 1),
            )
        else:
            add_empty_message(slide, "No team performance data available.")


def slides_match_results(prs, report):
    color_map = {"success": GREEN, "danger": RED, "warning": YELLOW}
    rows, colours = [], []

    for item in report.get("results", []):
        team_label = get_team_label(item)

        for match in item.get("match_results", []):
            rows.append([
                item.get("period_name", "-"), match.get("date", "-"),
                team_label, match.get("home_team", "-"),
                f'{match.get("home_score", 0)} - {match.get("away_score", 0)}',
                match.get("result", "-"), match.get("away_team", "-"),
            ])
            colours.append(color_map.get(match.get("result_color"), WHITE))

    if not rows:
        slide = new_slide(prs, "Team Match Results")
        add_empty_message(slide, "No match results available.")
        return

    for index, (chunk, colour_chunk) in enumerate(
        zip(chunked(rows, 10), chunked(colours, 10))
    ):
        slide = new_slide(
            prs,
            "Team Match Results" + (" (Continued)" if index else ""),
        )
        add_table(
            slide,
            ["Period", "Date", "Team", "Home Team",
             "Score", "Result", "Away Team"],
            chunk, x=0.45, y=1.4, w=12.4, row_height=0.48, font_size=9,
            row_colors=colour_chunk,
        )


def slides_progress(prs, report):
    teams = deep_teams(report)

    if not teams:
        slide = new_slide(prs, "Progress Analysis (Per-Game Basis)")
        add_empty_message(
            slide,
            "No progress analysis in this report. Generate the analysis "
            "again to include it.",
        )
        return

    for team in teams:
        label = get_team_label(team)

        # ---- per-game table + first findings
        headers, rows, flags = progress_table(team)
        colours = [
            rgb(LOW_SAMPLE_HEX) if f == "low"
            else rgb(TOTAL_ROW_HEX) if f == "total" else None
            for f in flags
        ]
        bold = [i for i, f in enumerate(flags, start=1) if f == "total"]

        slide = new_slide(prs, "Progress Analysis (Per-Game Basis)", label)
        add_table(
            slide, headers, rows, x=0.45, y=1.2, w=12.4,
            row_height=0.4, font_size=9,
            col_widths=[3.0] + [1.0] * 10, left_cols=(0,),
            row_colors=colours, bold_rows=bold,
        )

        table_bottom = 1.2 + 0.4 * (len(rows) + 1)
        add_note(
            slide,
            f"Per-game figures keep periods with different numbers of matches "
            f"comparable. Grey = fewer than {min_sample(report)} matches "
            "(low confidence). 'Pts % expected' is an indicator based on "
            "goals scored and conceded.",
            y=table_bottom + 0.1,
        )

        f_headers, f_rows, f_colours = findings_table(team)
        findings = list(zip(f_rows, f_colours))

        first_capacity = max(int((6.95 - (table_bottom + 0.75)) // 0.6), 0)
        chunks = [findings[:first_capacity]] + chunked(findings[first_capacity:], 10)

        for index, chunk in enumerate(chunks):
            target = slide
            y = table_bottom + 0.75

            if index:
                target = new_slide(
                    prs, "Findings" + (" (Continued)" if index > 1 else ""),
                    label,
                )
                y = 1.15

            for (category, message), hex_value in chunk:
                add_finding_box(target, hex_value, f"{category}: {message}", y)
                y += 0.6

        # ---- change vs previous period
        t_headers, t_rows, t_colours = trend_table(team)
        trend_chunks = chunked(
            list(zip(t_rows, t_colours)), 10)

        for index, chunk in enumerate(trend_chunks):
            slide = new_slide(
                prs,
                "Change vs Previous Period"
                + (" (Continued)" if index else ""),
                label,
            )
            add_table(
                slide, t_headers, [r for r, _ in chunk],
                x=0.45, y=1.3, w=12.4, row_height=0.45, font_size=9,
                col_widths=[4.6, 3.0, 1.1, 1.1, 1.1, 1.5],
                left_cols=(0, 1),
                row_colors=[rgb(c) for _, c in chunk],
            )

    # ---- most improved / biggest decline
    m_headers, m_rows, m_colours = league_movers_table(report)
    if m_rows:
        slide = new_slide(
            prs, "Most Improved and Biggest Decline",
            "Points per game vs previous period",
        )
        add_table(
            slide, m_headers, m_rows, y=1.4, row_height=0.5, font_size=10,
            col_widths=[2.0, 3.2, 3.0, 1.5, 1.5, 1.2],
            row_colors=[rgb(c) for c in m_colours],
        )


def slides_trend_charts(prs, report):
    drawn = False

    for chart in report.get("team_charts", []):
        specs, has_low = chart_specs(chart)

        if not specs:
            continue

        drawn = True
        slide = new_slide(prs, "Performance Trends (Per Game)",
                          get_team_label(chart))

        positions = [(0.45, 1.05), (6.85, 1.05), (0.45, 4.05), (6.85, 4.05)]

        for spec, (x, y) in zip(specs, positions):
            add_metric_chart(slide, spec, x, y, 6.05, 2.95)

        if has_low:
            add_note(
                slide,
                f"* Period with fewer than {min_sample(report)} matches "
                "(low confidence).",
                y=7.0,
            )

    if not drawn:
        slide = new_slide(prs, "Performance Trends (Per Game)")
        add_empty_message(slide, "No chart data available.")


def slides_shooting_passing(prs, report):
    rows = [
        [
            item.get("period_name"), get_team_label(item),
            item.get("shots", 0), item.get("shots_on_target", 0),
            f"{item.get('shooting_accuracy', 0)}%",
            item.get("passes_attempted", 0), item.get("passes_completed", 0),
            f"{item.get('pass_accuracy', 0)}%",
        ]
        for item in report.get("results", [])
    ]

    chunks = chunked(rows, 12) or [[]]

    for index, chunk in enumerate(chunks):
        slide = new_slide(
            prs,
            "Shooting and Passing Performance"
            + (" (Continued)" if index else ""),
        )

        if chunk:
            add_table(
                slide,
                ["Period", "Team", "Shots", "On Target", "Shooting %",
                 "Passes", "Completed", "Passing %"],
                chunk, y=1.3, row_height=0.4, font_size=9,
                col_widths=[2.6, 2.8, 1, 1, 1.1, 1, 1.1, 1.1],
                left_cols=(0, 1),
            )
        else:
            add_empty_message(slide, "No shooting or passing data available.")


def slides_insights(prs, report):
    rows = [
        [
            item.get("team_name"), item.get("period_name"),
            insight.get("category"), insight.get("metric"),
            insight.get("status"), insight.get("message"),
        ]
        for item in report.get("insights", [])
        for insight in item.get("insights", [])
    ]

    chunks = chunked(rows, 7) or [[]]

    for index, chunk in enumerate(chunks):
        slide = new_slide(
            prs,
            "Performance Insights" + (" (Continued)" if index else ""),
        )

        if chunk:
            add_table(
                slide,
                ["Team", "Period", "Category", "Metric", "Status",
                 "Observation"],
                chunk, y=1.3, row_height=0.65, font_size=8,
                col_widths=[1.6, 1.8, 1.2, 1.4, 1.2, 5.2],
                left_cols=(5,),
            )
        else:
            add_empty_message(slide, "No performance insights available.")


def slides_players(prs, report):
    results = report.get("results", [])
    player_analysis = report.get("player_analysis", [])

    minute_rows = [
        [
            item.get("period_name"), item.get("team_name"),
            player.get("player_name"), player.get("appearances", 0),
            player.get("minutes", 0),
        ]
        for item in results
        for player in item.get("player_details", [])
    ]

    chunks = chunked(minute_rows, 10)
    if chunks:
        for index, chunk in enumerate(chunks):
            slide = new_slide(
                prs, "Player Minutes" + (" (Continued)" if index else ""))
            add_table(
                slide,
                ["Period", "Team", "Player", "Appearances", "Minutes"],
                chunk, y=1.3, row_height=0.43, font_size=9,
            )
    else:
        slide = new_slide(prs, "Player Minutes")
        add_empty_message(slide, "No player appearance data available.")

    drawn = False

    for period in player_analysis:
        for team in period.get("teams", []):
            players = team.get("players", [])

            for index, chunk in enumerate(chunked(players, 8)):
                drawn = True
                slide = new_slide(
                    prs,
                    "Individual Player Performance"
                    + (" (Continued)" if index else ""),
                    f"{period.get('period_name', '-')} | "
                    f"{team.get('team_name', '-')}",
                )

                rows = [
                    [
                        p.get("player_name", "-"), p.get("appearances", 0),
                        p.get("starts", 0), p.get("substitute_appearances", 0),
                        p.get("minutes", 0),
                        p.get("average_minutes_per_appearance", 0),
                        p.get("goals", 0), p.get("assists", 0),
                        p.get("pre_assists", 0),
                        p.get("goal_contributions", 0),
                        p.get("shots", 0), p.get("shots_on_target", 0),
                    ]
                    for p in chunk
                ]

                add_table(
                    slide,
                    ["Player", "Apps", "Starts", "Sub Apps", "Minutes",
                     "Avg Min", "Goals", "Assists", "Pre-Assists",
                     "Contributions", "Shots", "On Target"],
                    rows, x=0.45, y=1.3, w=12.4, row_height=0.48,
                    font_size=8, col_widths=[2.4] + [1.0] * 11,
                    left_cols=(0,),
                )

    if not drawn:
        slide = new_slide(prs, "Individual Player Performance")
        add_empty_message(
            slide, "No individual player performance data available.")


def slides_technical(prs, report):
    def add_technical_slides(title, period_name, team_name, headers, rows,
                             chunk_size=8, font_size=8):
        chunks = chunked(rows, chunk_size) or [[]]

        for index, chunk in enumerate(chunks):
            slide = new_slide(
                prs, title + (" (Continued)" if index else ""),
                f"{period_name} | {team_name}",
            )

            if chunk:
                add_table(
                    slide, headers, chunk, x=0.45, y=1.3, w=12.4,
                    row_height=0.45, font_size=font_size,
                )
            else:
                add_empty_message(
                    slide, f"No {title.lower()} data available.")

    for period in report.get("technical_analysis", []):
        period_name = period.get("period_name", "-")

        for team in period.get("teams", []):
            team_name = team.get("team_name", "-")
            shooting = team.get("shooting", {})
            goalkeeping = team.get("goalkeeping", {})
            discipline = team.get("discipline", {})

            add_technical_slides(
                "Shooting Analysis", period_name, team_name,
                ["Shots", "On Target", "Goals", "Saved", "Blocked",
                 "Off Target", "Player Errors", "Accuracy %",
                 "Conversion %"],
                [[
                    shooting.get("shots", 0),
                    shooting.get("shots_on_target", 0),
                    shooting.get("goals", 0), shooting.get("saved", 0),
                    shooting.get("blocked", 0), shooting.get("off_target", 0),
                    shooting.get("player_errors", 0),
                    shooting.get("shooting_accuracy", 0),
                    shooting.get("conversion_rate", 0),
                ]],
            )

            breakdown_rows = []
            for category, items in [
                ("Outcome", shooting.get("outcomes", [])),
                ("Delivery Type", shooting.get("delivery_types", [])),
                ("Body Part", shooting.get("body_parts", [])),
                ("Shot Location", shooting.get("locations", [])),
            ]:
                for entry in items:
                    breakdown_rows.append([
                        category, entry.get("name", "-"), entry.get("count", 0),
                    ])

            add_technical_slides(
                "Shot Breakdowns", period_name, team_name,
                ["Breakdown Type", "Category", "Count"],
                breakdown_rows, chunk_size=12, font_size=9,
            )

            goalkeeper_rows = [
                [
                    gk.get("player_name", "-"), gk.get("matches_played", 0),
                    gk.get("starts", 0), gk.get("substitute_appearances", 0),
                    gk.get("minutes", 0), gk.get("average_minutes", 0),
                    gk.get("clean_sheets", 0),
                    gk.get("clean_sheet_percentage", 0),
                    gk.get("team_goals_conceded", 0),
                    gk.get("missing_entry_time", 0),
                    gk.get("invalid_time_intervals", 0),
                ]
                for gk in goalkeeping.get("goalkeepers", [])
            ]

            add_technical_slides(
                "Goalkeeper Performance", period_name, team_name,
                ["Goalkeeper", "Apps", "Starts", "Sub Apps", "Minutes",
                 "Avg Min", "Clean Sheets", "Clean Sheet %",
                 "Team Goals Conceded", "Missing Entry", "Invalid Times"],
                goalkeeper_rows, chunk_size=7, font_size=7,
            )

            add_technical_slides(
                "Discipline Analysis", period_name, team_name,
                ["Fouls Committed", "Fouls Won", "No Card Fouls",
                 "Yellow Cards", "Red Cards", "Total Cards"],
                [[
                    discipline.get("fouls_committed", 0),
                    discipline.get("fouls_won", 0),
                    discipline.get("no_card_fouls", 0),
                    discipline.get("yellow_cards", 0),
                    discipline.get("red_cards", 0),
                    discipline.get("total_cards", 0),
                ]],
                font_size=9,
            )

    slide = new_slide(prs, "Goalkeeper Data Note")
    add_text(
        slide,
        "Team Goals Conceded represents the team's total goals conceded in "
        "matches where the goalkeeper appeared. It is not individually "
        "attributed when multiple goalkeepers played in the same match.",
        0.9, 2.0, 11.5, 1.2, size=17, color=DARK, align=PP_ALIGN.CENTER,
    )


# ---------------------------------------------------------------- main
def export_analysis_pptx(run):
    report = run.results_snapshot or {}

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(7.5)

    # Order follows the analysis page.
    slide_cover(prs, run, report)
    slides_games_summary(prs, report)
    slides_league(prs, report)
    slide_squad_photo(prs, report)
    slide_executive_summary(prs, report)
    slides_team_performance(prs, report)
    slides_match_results(prs, report)
    slides_progress(prs, report)
    slides_players(prs, report)
    slides_shooting_passing(prs, report)
    slides_technical(prs, report)
    slides_trend_charts(prs, report)
    slides_insights(prs, report)

    # Add the Azam FC logo to every slide, including the cover.
    logo_bytes = get_team_logo_bytes(report)
    add_logo_to_all_slides(prs, logo_bytes)

    buffer = BytesIO()
    prs.save(buffer)
    buffer.seek(0)

    response = HttpResponse(
        buffer.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "presentationml.presentation"
        ),
    )
    response["Content-Disposition"] = (
        f'attachment; filename="performance_analysis_{run.id}.pptx"'
    )

    return response
