from io import BytesIO
from xml.sax.saxutils import escape

from django.http import HttpResponse

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.linecharts import HorizontalLineChart
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.graphics.widgets.markers import makeMarker
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
    KeepTogether,
)
from reportlab.platypus import Image as PDFImage
from django.core.files.storage import default_storage
from reportlab.lib.utils import ImageReader
from PIL import Image as PILImage

from .export_helpers import (
    BLUE_HEX,
    LOW_SAMPLE_HEX,
    NAVY_HEX,
    ROW_LABEL_HEX,
    TOTAL_ROW_HEX,
    chart_specs,
    deep_teams,
    findings_table,
    games_summary_periods,
    games_summary_table,
    LEAGUE_NOTE,
    league_periods,
    league_table_caption,
    league_table_rows,
    get_squad_photo_bytes,
    get_team_label,
    league_movers_table,
    min_sample,
    period_caption,
    pie_slices,
    progress_table,
    trend_table,
)

NAVY = colors.HexColor("#" + NAVY_HEX)
BLUE = colors.HexColor("#D9EAF7")
LIGHT_GREY = colors.HexColor("#F3F5F7")
DARK_GREY = colors.HexColor("#555555")
WHITE = colors.white


def hx(hex_value):
    return colors.HexColor("#" + hex_value)


# --------------------------------------------------------------- styles
def make_styles():
    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="ReportTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=25,
        textColor=NAVY,
        alignment=TA_CENTER,
        spaceAfter=8 * mm,
    ))

    styles.add(ParagraphStyle(
        name="TableHeaderText",
        parent=styles["BodyText"],
        fontName="Helvetica-Bold",
        fontSize=7,
        leading=9,
        textColor=WHITE,
    ))

    styles.add(ParagraphStyle(
        name="SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        textColor=NAVY,
        spaceBefore=5 * mm,
        spaceAfter=3 * mm,
    ))

    styles.add(ParagraphStyle(
        name="SmallText",
        parent=styles["BodyText"],
        fontSize=8,
        leading=10,
    ))

    styles.add(ParagraphStyle(
        name="MutedText",
        parent=styles["BodyText"],
        fontSize=8,
        leading=10,
        textColor=DARK_GREY,
    ))

    styles.add(ParagraphStyle(
        name="TableText",
        parent=styles["BodyText"],
        fontSize=7,
        leading=9,
    ))

    styles.add(ParagraphStyle(
        name="InsightText",
        parent=styles["BodyText"],
        fontSize=9,
        leading=12,
        spaceAfter=3 * mm,
    ))

    return styles


def cell(value, style, bold=False):
    if value is None or value == "":
        value = "-"
    text = escape(str(value))
    if bold:
        text = f"<b>{text}</b>"
    return Paragraph(text, style)


def make_table(headers, rows, widths=None, row_colors=None,
               header_bg=None, bold_rows=None):
    """
    row_colors: list of colours, one per data row (None/WHITE = default).
    bold_rows: 1-based data-row numbers to print in bold.
    """
    styles = make_styles()
    bold_rows = set(bold_rows or [])

    table_data = [
        [cell(value, styles["TableHeaderText"]) for value in headers]
    ]

    for row_number, row in enumerate(rows, start=1):
        table_data.append([
            cell(value, styles["TableText"], bold=row_number in bold_rows)
            for value in row
        ])

    table = Table(
        table_data,
        colWidths=widths,
        repeatRows=1,
        hAlign="LEFT",
    )

    table_style = [
        ("BACKGROUND", (0, 0), (-1, 0), header_bg or NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D5DDE5")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT_GREY]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]

    for row_number, color in enumerate(row_colors or [], start=1):
        if color:
            table_style.append(
                ("BACKGROUND", (0, row_number), (-1, row_number), color)
            )

    table.setStyle(TableStyle(table_style))

    return table






def get_team_logo_bytes(report):
    logo_path = report.get("team_logo_path")

    if not logo_path or not default_storage.exists(logo_path):
        return None

    with default_storage.open(logo_path, "rb") as logo_file:
        raw_bytes = logo_file.read()

    with PILImage.open(BytesIO(raw_bytes)) as image:
        output = BytesIO()
        image.convert("RGBA").save(output, format="PNG")

    return output.getvalue()





def add_page_number(canvas, doc, logo_bytes=None):
    canvas.saveState()

    page_width, page_height = doc.pagesize

    # -------------------------------------------------
    # AZAM FC LOGO - EVERY PAGE
    # -------------------------------------------------
    if logo_bytes:
        with PILImage.open(BytesIO(logo_bytes)) as image:
            image_width, image_height = image.size

        max_width = 16 * mm
        max_height = 16 * mm

        ratio = min(
            max_width / image_width,
            max_height / image_height,
        )

        display_width = image_width * ratio
        display_height = image_height * ratio

        canvas.drawImage(
            ImageReader(BytesIO(logo_bytes)),
            12 * mm,
            page_height - 20 * mm,
            width=display_width,
            height=display_height,
            mask="auto",
        )

    # -------------------------------------------------
    # FOOTER
    # -------------------------------------------------
    canvas.setStrokeColor(colors.HexColor("#D5DDE5"))
    canvas.line(
        15 * mm,
        13 * mm,
        page_width - 15 * mm,
        13 * mm,
    )

    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(DARK_GREY)

    canvas.drawString(
        15 * mm,
        8 * mm,
        "Football Performance Analysis",
    )

    canvas.drawRightString(
        page_width - 15 * mm,
        8 * mm,
        f"Page {doc.page}",
    )

    canvas.restoreState()

def empty_note(text, styles):
    return Paragraph(text, styles["SmallText"])


# ------------------------------------------------------- games summary
def pie_drawing(period, width=78 * mm, height=56 * mm):
    """Win / Draw / Lose pie (green / yellow / red) with a legend."""
    slices = pie_slices(period)
    total = sum(s["value"] for s in slices)

    drawing = Drawing(width, height)

    if not total:
        drawing.add(String(width / 2, height / 2, "No games to chart",
                           textAnchor="middle", fontSize=9))
        return drawing

    size = 34 * mm
    pie = Pie()
    pie.x = (width - size) / 2
    pie.y = height - size - 4 * mm
    pie.width = size
    pie.height = size
    pie.data = [s["value"] for s in slices]
    pie.labels = [f"{s['pct']}%" if s["pct"] >= 4 else "" for s in slices]
    pie.sideLabels = 0
    pie.slices.strokeColor = WHITE
    pie.slices.strokeWidth = 1.5
    pie.slices.labelRadius = 0.62
    pie.slices.fontName = "Helvetica-Bold"
    pie.slices.fontSize = 9

    for index, s in enumerate(slices):
        pie.slices[index].fillColor = hx(s["hex"])
        pie.slices[index].fontColor = (
            colors.HexColor("#212529") if s["hex"] == "FFC107" else WHITE
        )

    drawing.add(pie)

    # legend
    legend_y = 12 * mm
    for s in slices:
        drawing.add(Rect(4 * mm, legend_y, 3 * mm, 3 * mm,
                         fillColor=hx(s["hex"]), strokeColor=None))
        drawing.add(String(9 * mm, legend_y + 0.3 * mm,
                           f"{s['label']} - {s['pct']}% ({s['value']})",
                           fontSize=8, fontName="Helvetica"))
        legend_y -= 4.5 * mm

    return drawing


def games_summary_block(period, styles, doc_width):
    """Heading, summary table (left) and pie chart (right) for one period."""
    headers, rows = games_summary_table(period)
    column_count = len(headers)

    label_width = 22 * mm
    pie_width = 80 * mm
    column_width = min(
        24 * mm,
        (doc_width - pie_width - 6 * mm - label_width) / (column_count - 1),
    )
    table_width = label_width + column_width * (column_count - 1)

    table = Table(
        [headers] + rows,
        colWidths=[label_width] + [column_width] * (column_count - 1),
        rowHeights=[9 * mm] + [11 * mm] * len(rows),
    )

    # shrink the header font so long labels (e.g. DEVELOPMENT) always fit
    longest = max(len(str(h)) for h in headers)
    header_font = max(6, min(9, (column_width - 8) / (longest * 0.72)))

    table_style = [
        ("BACKGROUND", (0, 0), (-1, 0), hx(BLUE_HEX)),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), header_font),
        ("FONTSIZE", (0, 1), (-1, -1), 12),
        ("FONTSIZE", (0, 1), (0, -1), 9),
        ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (-1, 1), (-1, -1), "Helvetica-Bold"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9AA5B1")),
    ]

    for row_number, row in enumerate(rows, start=1):
        table_style.append((
            "TEXTCOLOR", (0, row_number), (0, row_number),
            hx(ROW_LABEL_HEX.get(row[0], "212529")),
        ))

    table.setStyle(TableStyle(table_style))

    side_by_side = Table(
        [[table, pie_drawing(period, width=pie_width)]],
        colWidths=[table_width + 6 * mm, pie_width],
        hAlign="LEFT",
    )
    side_by_side.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))

    return KeepTogether([
        Paragraph(f"<b>{escape(str(period.get('period_name', '-')))}</b>",
                  styles["SmallText"]),
        Paragraph(escape(period_caption(period)), styles["MutedText"]),
        Spacer(1, 2 * mm),
        side_by_side,
        Spacer(1, 4 * mm),
    ])


def section_games_summary(report, styles, doc):
    flowables = [Paragraph("Games Summary", styles["SectionHeading"])]

    periods = games_summary_periods(report)

    if not periods:
        flowables.append(empty_note(
            "No games summary in this report. Generate the analysis again "
            "to include it.", styles))
        return flowables

    for period in periods:
        flowables.append(games_summary_block(period, styles, doc.width))

    return flowables



# --------------------------------------------------------- league tables
def section_league_tables(report, styles):
    flowables = [
        Paragraph("League Standings", styles["SectionHeading"]),
        Paragraph(escape(LEAGUE_NOTE), styles["MutedText"]),
        Spacer(1, 3 * mm),
    ]

    periods = league_periods(report)

    if not periods:
        flowables.append(empty_note(
            "No league standings in this report. Generate the analysis "
            "again to include them.", styles))
        return flowables

    for period in periods:
        flowables.append(Paragraph(
            f"<b>{escape(str(period.get('period_name', '-')))}</b> - "
            f"standings as at {escape(str(period.get('as_of_date', '-')))}",
            styles["SmallText"],
        ))
        flowables.append(Spacer(1, 2 * mm))

        tables = period.get("tables") or []

        if not tables:
            flowables.append(empty_note(
                "No league competition matches found for the selected teams "
                "in this period.", styles))
            flowables.append(Spacer(1, 4 * mm))
            continue

        for table in tables:
            headers, rows, hexes, bold = league_table_rows(table)

            block = [
                Paragraph(f"<b>{escape(league_table_caption(table))}</b>",
                          styles["SmallText"]),
                Spacer(1, 1.5 * mm),
                make_table(
                    headers, rows,
                    [14 * mm, 14 * mm, 70 * mm] + [16 * mm] * 8,
                    row_colors=[hx(h) if h else None for h in hexes],
                    bold_rows=bold,
                ),
            ]

            if table.get("warning"):
                block.append(Spacer(1, 1 * mm))
                block.append(Paragraph(
                    f"<b>Note:</b> {escape(table['warning'])}",
                    styles["MutedText"],
                ))

            block.append(Spacer(1, 5 * mm))
            flowables.append(KeepTogether(block))

    return flowables


# ----------------------------------------------------- native PDF charts
def _style_category_axis(axis, labels):
    axis.categoryNames = labels
    axis.labels.fontName = "Helvetica"
    axis.labels.fontSize = 7
    axis.labels.angle = 15
    axis.labels.boxAnchor = "ne"
    axis.labels.dy = -2


def line_drawing(spec, width, height):
    drawing = Drawing(width, height)

    chart = HorizontalLineChart()
    chart.x = 14 * mm
    chart.y = 16 * mm
    chart.width = width - 20 * mm
    chart.height = height - 22 * mm
    chart.data = [tuple(values) for _, values, _ in spec["series"]]

    _style_category_axis(chart.categoryAxis, spec["labels"])

    chart.valueAxis.valueMin = 0
    if spec.get("y_max"):
        chart.valueAxis.valueMax = spec["y_max"]
    chart.valueAxis.labels.fontName = "Helvetica"
    chart.valueAxis.labels.fontSize = 7

    # value labels above each point (blank where there is no data)
    chart.lineLabelFormat = "values"
    chart.lineLabelArray = [
        [("" if value is None else f"{value:g}") for value in values]
        for _, values, _ in spec["series"]
    ]
    chart.lineLabels.fontName = "Helvetica"
    chart.lineLabels.fontSize = 7
    chart.lineLabels.dy = 7

    for index, (_, _, hex_value) in enumerate(spec["series"]):
        chart.lines[index].strokeColor = hx(hex_value)
        chart.lines[index].strokeWidth = 2
        chart.lines[index].symbol = makeMarker("FilledCircle")
        chart.lines[index].symbol.size = 5
        chart.lines[index].symbol.fillColor = hx(hex_value)

    drawing.add(chart)
    return drawing


def bar_drawing(spec, width, height):
    drawing = Drawing(width, height)

    chart = VerticalBarChart()
    chart.x = 14 * mm
    chart.y = 16 * mm
    chart.width = width - 20 * mm
    chart.height = height - 30 * mm
    chart.data = [
        tuple(value or 0 for value in values)
        for _, values, _ in spec["series"]
    ]

    _style_category_axis(chart.categoryAxis, spec["labels"])

    chart.valueAxis.valueMin = 0
    chart.valueAxis.labels.fontName = "Helvetica"
    chart.valueAxis.labels.fontSize = 7
    chart.barLabelFormat = "%0.2f"
    chart.barLabels.fontName = "Helvetica"
    chart.barLabels.fontSize = 6
    chart.barLabels.nudge = 5
    chart.groupSpacing = 8
    chart.barSpacing = 1

    for index, (_, _, hex_value) in enumerate(spec["series"]):
        chart.bars[index].fillColor = hx(hex_value)
        chart.bars[index].strokeColor = None

    drawing.add(chart)

    # legend (top)
    legend_x = 14 * mm
    for name, _, hex_value in spec["series"]:
        drawing.add(Rect(legend_x, height - 6 * mm, 3 * mm, 3 * mm,
                         fillColor=hx(hex_value), strokeColor=None))
        drawing.add(String(legend_x + 4.5 * mm, height - 5.6 * mm, name,
                           fontName="Helvetica", fontSize=7))
        legend_x += 48 * mm

    return drawing


def team_chart_block(chart, styles, doc_width, sample_limit):
    specs, has_low = chart_specs(chart)

    if not specs:
        return []

    cell_width = (doc_width - 4 * mm) / 2
    chart_width = cell_width - 4 * mm
    chart_height = 56 * mm

    cells = []
    for spec in specs:
        drawing = (
            bar_drawing(spec, chart_width, chart_height)
            if spec["kind"] == "bar"
            else line_drawing(spec, chart_width, chart_height)
        )
        cells.append([
            Paragraph(f"<b>{escape(spec['title'])}</b>", styles["SmallText"]),
            drawing,
        ])

    rows = [cells[i:i + 2] for i in range(0, len(cells), 2)]
    if len(rows[-1]) == 1:
        rows[-1].append("")

    grid = Table(rows, colWidths=[cell_width, cell_width], hAlign="LEFT")
    grid.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.35, colors.HexColor("#D5DDE5")),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D5DDE5")),
    ]))

    parts = [
        Paragraph(f"<b>{escape(get_team_label(chart))}</b>",
                  styles["SmallText"]),
        Spacer(1, 2 * mm),
        grid,
    ]

    if has_low:
        parts.append(Paragraph(
            f"* Period with fewer than {sample_limit} matches "
            f"(low confidence).",
            styles["MutedText"],
        ))

    parts.append(Spacer(1, 4 * mm))
    return [KeepTogether(parts)]


def section_trend_charts(report, styles, doc):
    flowables = [
        Paragraph("Performance Trends", styles["SectionHeading"]),
        Paragraph(
            "Charts use per-game values, so periods with different numbers "
            "of matches are comparable.",
            styles["MutedText"],
        ),
        Spacer(1, 2 * mm),
    ]

    blocks = []
    for chart in report.get("team_charts") or []:
        blocks.extend(
            team_chart_block(chart, styles, doc.width, min_sample(report))
        )

    if not blocks:
        flowables.append(empty_note("No chart data available.", styles))
        return flowables

    return flowables + blocks


# ------------------------------------------------- progress analysis
def section_progress(report, styles, doc):
    flowables = [
        Paragraph("Progress Analysis (Per-Game Basis)", styles["SectionHeading"]),
        Paragraph(
            "Per-game figures make periods with different numbers of matches "
            f"comparable. Periods with fewer than {min_sample(report)} "
            "matches are flagged as low confidence. 'Pts % expected' is an "
            "indicator based on goals scored and conceded.",
            styles["MutedText"],
        ),
        Spacer(1, 3 * mm),
    ]

    teams = deep_teams(report)

    if not teams:
        flowables.append(empty_note(
            "No progress analysis in this report. Generate the analysis "
            "again to include it.", styles))
        return flowables

    for team in teams:
        parts = [Paragraph(
            f"<b>{escape(get_team_label(team))}</b>", styles["SmallText"]
        ), Spacer(1, 2 * mm)]

        headers, rows, flags = progress_table(team)

        row_colors = []
        bold_rows = []
        for index, flag in enumerate(flags, start=1):
            if flag == "low":
                row_colors.append(hx(LOW_SAMPLE_HEX))
            elif flag == "total":
                row_colors.append(hx(TOTAL_ROW_HEX))
                bold_rows.append(index)
            else:
                row_colors.append(None)

        parts.append(make_table(
            headers, rows,
            [52 * mm] + [20 * mm] * 10,
            row_colors=row_colors,
            bold_rows=bold_rows,
        ))
        flowables.append(KeepTogether(parts))

        # trend vs previous period
        t_headers, t_rows, t_colors = trend_table(team)
        if t_rows:
            flowables.append(Spacer(1, 3 * mm))
            flowables.append(Paragraph(
                "<b>Change vs previous period</b>", styles["SmallText"]))
            flowables.append(Spacer(1, 1 * mm))
            flowables.append(make_table(
                t_headers, t_rows,
                [72 * mm, 62 * mm, 28 * mm, 28 * mm, 28 * mm, 32 * mm],
                row_colors=[hx(c) for c in t_colors],
            ))

        # written findings
        f_headers, f_rows, f_colors = findings_table(team)
        if f_rows:
            flowables.append(Spacer(1, 3 * mm))
            flowables.append(Paragraph("<b>Findings</b>", styles["SmallText"]))
            flowables.append(Spacer(1, 1 * mm))
            flowables.append(make_table(
                f_headers, f_rows,
                [38 * mm, 224 * mm],
                row_colors=[hx(c) for c in f_colors],
            ))

        flowables.append(Spacer(1, 7 * mm))

    # league-wide movers
    m_headers, m_rows, m_colors = league_movers_table(report)
    if m_rows:
        flowables.append(Paragraph(
            "Most Improved and Biggest Decline (points per game)",
            styles["SectionHeading"],
        ))
        flowables.append(make_table(
            m_headers, m_rows,
            [40 * mm, 60 * mm, 55 * mm, 35 * mm, 35 * mm, 30 * mm],
            row_colors=[hx(c) for c in m_colors],
        ))

    return flowables


# ------------------------------------------------------- other sections
def section_title(run, report, styles):
    analysis = report.get("analysis", {})

    generated = (
        run.generated_at.strftime("%d %B %Y, %H:%M")
        if run.generated_at else "-"
    )

    return [
        Paragraph("FOOTBALL PERFORMANCE ANALYSIS", styles["ReportTitle"]),
        Paragraph(escape(analysis.get("name", run.analysis.name)),
                  styles["Heading1"]),
        Paragraph(
            f"<b>Generated:</b> {generated} &nbsp;&nbsp; "
            f"<b>Analysis Type:</b> {analysis.get('analysis_type', '-')}",
            styles["SmallText"],
        ),
        Spacer(1, 5 * mm),
    ]


def section_overview(run, report, styles):
    teams = report.get("teams", [])
    periods = report.get("periods", [])

    flowables = [Paragraph("Analysis Overview", styles["SectionHeading"])]

    overview_rows = [
        ["Selected Teams",
         ", ".join(team.get("name", "") for team in teams) or "-"],
        ["Number of Teams", len(teams)],
        ["Number of Periods", len(periods)],
        ["Generated By", str(run.generated_by) if run.generated_by else "-"],
    ]
    flowables.append(make_table(["Item", "Details"], overview_rows))
    flowables.append(Spacer(1, 4 * mm))

    flowables.append(Paragraph("Reporting Periods", styles["SectionHeading"]))

    period_rows = [
        [p.get("name"), p.get("start_date"), p.get("end_date")]
        for p in periods
    ]

    if period_rows:
        flowables.append(make_table(
            ["Period", "Start Date", "End Date"],
            period_rows,
            [100 * mm, 45 * mm, 45 * mm],
        ))
    else:
        flowables.append(empty_note("No reporting periods available.", styles))

    return flowables


def section_squad_photo(report, styles, doc):
    photo_bytes = get_squad_photo_bytes(report)

    if not photo_bytes:
        return []

    squad_image = PDFImage(BytesIO(photo_bytes))

    max_height = 100 * mm
    scale = min(
        doc.width / squad_image.imageWidth,
        max_height / squad_image.imageHeight,
    )
    squad_image.drawWidth = squad_image.imageWidth * scale
    squad_image.drawHeight = squad_image.imageHeight * scale

    return [
        Paragraph("Squad Photo", styles["SectionHeading"]),
        squad_image,
        Spacer(1, 4 * mm),
    ]


def section_team_performance(report, styles):
    results = report.get("results", [])

    flowables = [Paragraph("Team Performance", styles["SectionHeading"])]

    headers = [
        "Period", "Team", "Played", "W", "D", "L",
        "GF", "GA", "GD", "Pts", "Win %",
        "Players", "Minutes",
    ]

    rows = [
        [
            item.get("period_name", "-"),
            get_team_label(item),
            item.get("played", 0),
            item.get("won", 0),
            item.get("drawn", 0),
            item.get("lost", 0),
            item.get("goals_for", 0),
            item.get("goals_against", 0),
            item.get("goal_difference", 0),
            item.get("points", 0),
            item.get("win_percentage", 0),
            item.get("players_used", 0),
            item.get("total_player_minutes", 0),
        ]
        for item in results
    ]

    if rows:
        flowables.append(make_table(headers, rows))
    else:
        flowables.append(empty_note(
            "No team performance results available.", styles))

    flowables.append(Spacer(1, 4 * mm))
    return flowables


def section_match_results(report, styles):
    results = report.get("results", [])

    flowables = [Paragraph("Team Match Results", styles["SectionHeading"])]

    color_map = {
        "success": colors.HexColor("#C6EFCE"),
        "danger": colors.HexColor("#FFC7CE"),
        "warning": colors.HexColor("#FFEB9C"),
    }

    rows, row_colors = [], []

    for item in results:
        team_label = get_team_label(item)

        for match in item.get("match_results", []):
            rows.append([
                item.get("period_name", "-"),
                match.get("date", "-"),
                team_label,
                match.get("home_team", "-"),
                f'{match.get("home_score", 0)} - {match.get("away_score", 0)}',
                match.get("result", "-"),
                match.get("away_team", "-"),
            ])
            row_colors.append(color_map.get(match.get("result_color"), WHITE))

    if rows:
        flowables.append(make_table(
            ["Period", "Date", "Team", "Home Team",
             "Score", "Result", "Away Team"],
            rows,
            [35 * mm, 22 * mm, 35 * mm, 43 * mm, 18 * mm, 20 * mm, 43 * mm],
            row_colors=row_colors,
        ))
    else:
        flowables.append(empty_note("No match results available.", styles))

    flowables.append(Spacer(1, 5 * mm))
    return flowables


def section_player_performance(report, styles):
    results = report.get("results", [])
    player_analysis = report.get("player_analysis", [])

    flowables = [Paragraph("Player Minutes", styles["SectionHeading"])]

    minute_rows = []
    for item in results:
        for player in item.get("player_details", []):
            minute_rows.append([
                item.get("period_name", "-"),
                item.get("team_name", "-"),
                player.get("player_name", "-"),
                player.get("appearances", 0),
                player.get("minutes", 0),
            ])

    if minute_rows:
        flowables.append(make_table(
            ["Period", "Team", "Player", "Appearances", "Minutes"],
            minute_rows,
        ))
    else:
        flowables.append(empty_note(
            "No player appearance or minute data available.", styles))

    flowables.append(PageBreak())
    flowables.append(Paragraph(
        "Individual Player Performance", styles["SectionHeading"]))

    headers = [
        "Player", "Apps", "Starts", "Sub Apps",
        "Minutes", "Avg Min", "Goals", "Assists",
        "Pre-Assists", "Contributions", "Shots", "On Target",
    ]

    player_count = 0

    for period in player_analysis:
        period_name = period.get("period_name", "-")

        for team in period.get("teams", []):
            players = team.get("players", [])
            if not players:
                continue

            flowables.append(Paragraph(
                f"<b>{escape(period_name)} - "
                f"{escape(team.get('team_name', '-'))}</b>",
                styles["SmallText"],
            ))
            flowables.append(Spacer(1, 2 * mm))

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
                    p.get("shots", 0),
                    p.get("shots_on_target", 0),
                ]
                for p in players
            ]
            player_count += len(rows)

            flowables.append(make_table(
                headers, rows,
                [39 * mm, 12 * mm, 12 * mm, 15 * mm, 15 * mm, 16 * mm,
                 12 * mm, 13 * mm, 17 * mm, 19 * mm, 12 * mm, 15 * mm],
            ))
            flowables.append(Spacer(1, 4 * mm))

    if not player_count:
        flowables.append(empty_note(
            "No individual player performance data available.", styles))

    return flowables


def section_technical(report, styles):
    results = report.get("results", [])
    technical_analysis = report.get("technical_analysis", [])

    flowables = [Paragraph(
        "Shooting and Passing Performance", styles["SectionHeading"])]

    rows = [
        [
            item.get("period_name", "-"),
            item.get("team_name", "-"),
            item.get("shots", 0),
            item.get("shots_on_target", 0),
            item.get("shooting_accuracy", 0),
            item.get("passes_attempted", 0),
            item.get("passes_completed", 0),
            item.get("pass_accuracy", 0),
        ]
        for item in results
    ]

    if rows:
        flowables.append(make_table(
            ["Period", "Team", "Shots", "On Target",
             "Shooting Accuracy %", "Passes", "Completed",
             "Passing Accuracy %"],
            rows,
        ))
    else:
        flowables.append(empty_note(
            "No shooting or passing data available.", styles))

    flowables.append(PageBreak())
    flowables.append(Paragraph(
        "Detailed Technical Analysis", styles["SectionHeading"]))

    shooting_rows, breakdown_rows = [], []
    goalkeeper_rows, discipline_rows = [], []

    for period in technical_analysis:
        period_name = period.get("period_name", "-")

        for team in period.get("teams", []):
            team_name = team.get("team_name", "-")
            shooting = team.get("shooting", {})
            goalkeeping = team.get("goalkeeping", {})
            discipline = team.get("discipline", {})

            shooting_rows.append([
                period_name, team_name,
                team.get("matches_played", 0),
                shooting.get("shots", 0),
                shooting.get("shots_on_target", 0),
                shooting.get("goals", 0),
                shooting.get("saved", 0),
                shooting.get("blocked", 0),
                shooting.get("off_target", 0),
                shooting.get("player_errors", 0),
                shooting.get("shooting_accuracy", 0),
                shooting.get("conversion_rate", 0),
            ])

            for category, items in [
                ("Outcome", shooting.get("outcomes", [])),
                ("Delivery Type", shooting.get("delivery_types", [])),
                ("Body Part", shooting.get("body_parts", [])),
                ("Shot Location", shooting.get("locations", [])),
            ]:
                for entry in items:
                    breakdown_rows.append([
                        period_name, team_name, category,
                        entry.get("name", "-"), entry.get("count", 0),
                    ])

            for gk in goalkeeping.get("goalkeepers", []):
                goalkeeper_rows.append([
                    period_name, team_name,
                    gk.get("player_name", "-"),
                    gk.get("matches_played", 0),
                    gk.get("starts", 0),
                    gk.get("substitute_appearances", 0),
                    gk.get("minutes", 0),
                    gk.get("average_minutes", 0),
                    gk.get("clean_sheets", 0),
                    gk.get("clean_sheet_percentage", 0),
                    gk.get("team_goals_conceded", 0),
                    gk.get("missing_entry_time", 0),
                    gk.get("invalid_time_intervals", 0),
                ])

            discipline_rows.append([
                period_name, team_name,
                team.get("matches_played", 0),
                discipline.get("fouls_committed", 0),
                discipline.get("fouls_won", 0),
                discipline.get("no_card_fouls", 0),
                discipline.get("yellow_cards", 0),
                discipline.get("red_cards", 0),
                discipline.get("total_cards", 0),
            ])

    flowables.append(Paragraph("Shooting Analysis", styles["SectionHeading"]))
    if shooting_rows:
        flowables.append(make_table(
            ["Period", "Team", "Matches", "Shots", "On Target", "Goals",
             "Saved", "Blocked", "Off Target", "Player Errors",
             "Accuracy %", "Conversion %"],
            shooting_rows,
            [25 * mm, 35 * mm, 18 * mm, 14 * mm, 18 * mm, 14 * mm,
             14 * mm, 14 * mm, 17 * mm, 18 * mm, 23 * mm, 23 * mm],
        ))
    else:
        flowables.append(empty_note("No shooting analysis available.", styles))

    flowables.append(Spacer(1, 4 * mm))
    flowables.append(Paragraph("Shot Breakdowns", styles["SectionHeading"]))
    if breakdown_rows:
        flowables.append(make_table(
            ["Period", "Team", "Breakdown Type", "Category", "Count"],
            breakdown_rows,
            [35 * mm, 45 * mm, 45 * mm, 100 * mm, 20 * mm],
        ))
    else:
        flowables.append(empty_note("No shot breakdown data available.", styles))

    flowables.append(Spacer(1, 4 * mm))
    flowables.append(Paragraph("Goalkeeper Performance", styles["SectionHeading"]))
    if goalkeeper_rows:
        flowables.append(make_table(
            ["Period", "Team", "Goalkeeper", "Apps", "Starts", "Sub Apps",
             "Minutes", "Avg Min", "Clean Sheets", "Clean Sheet %",
             "Team Goals Conceded", "Missing Entry", "Invalid Times"],
            goalkeeper_rows,
            [22 * mm, 27 * mm, 33 * mm, 12 * mm, 12 * mm, 17 * mm,
             15 * mm, 15 * mm, 19 * mm, 19 * mm, 28 * mm, 18 * mm, 18 * mm],
        ))
        flowables.append(Spacer(1, 2 * mm))
        flowables.append(Paragraph(
            "<b>Note:</b> Team Goals Conceded represents the team's total "
            "goals conceded in matches where the goalkeeper appeared. It is "
            "not individually attributed when multiple goalkeepers played in "
            "the same match.",
            styles["SmallText"],
        ))
    else:
        flowables.append(empty_note("No goalkeeper data available.", styles))

    flowables.append(Spacer(1, 4 * mm))
    flowables.append(Paragraph("Discipline Analysis", styles["SectionHeading"]))
    if discipline_rows:
        flowables.append(make_table(
            ["Period", "Team", "Matches", "Fouls Committed", "Fouls Won",
             "No Card", "Yellow Cards", "Red Cards", "Total Cards"],
            discipline_rows,
            [27 * mm, 35 * mm, 20 * mm, 35 * mm, 25 * mm, 25 * mm,
             25 * mm, 22 * mm, 25 * mm],
        ))
    else:
        flowables.append(empty_note("No discipline data available.", styles))

    return flowables


def section_insights(report, styles):
    flowables = [Paragraph("Football Performance Insights",
                           styles["SectionHeading"])]

    count = 0
    for item in report.get("insights", []):
        for insight in item.get("insights", []):
            count += 1
            flowables.append(KeepTogether([
                Paragraph(
                    f"<b>{escape(str(item.get('team_name', '-')))} - "
                    f"{escape(str(item.get('period_name', '-')))}</b>",
                    styles["SmallText"],
                ),
                Paragraph(
                    f"<b>{escape(str(insight.get('category', 'General')))} | "
                    f"{escape(str(insight.get('metric', '-')))} | "
                    f"{escape(str(insight.get('status', '-')))}</b>",
                    styles["SmallText"],
                ),
                Paragraph(escape(str(insight.get("message", ""))),
                          styles["InsightText"]),
            ]))

    if not count:
        flowables.append(empty_note(
            "No performance insights available.", styles))

    return flowables


# ------------------------------------------------------------- main
def export_analysis_pdf(run):
    report = run.results_snapshot or {}
    analysis = report.get("analysis", {})

    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=25 * mm,
        bottomMargin=19 * mm,
        title=analysis.get("name", run.analysis.name),
        author="Football Performance Analysis",
    )

    styles = make_styles()
    story = []

    # Order follows the analysis page.
    story += section_title(run, report, styles)
    story += section_overview(run, report, styles)

    story.append(PageBreak())
    story += section_games_summary(report, styles, doc)

    story.append(PageBreak())
    story += section_league_tables(report, styles)

    story += section_squad_photo(report, styles, doc)

    story.append(PageBreak())
    story += section_team_performance(report, styles)
    story += section_match_results(report, styles)

    story.append(PageBreak())
    story += section_progress(report, styles, doc)

    story.append(PageBreak())
    story += section_player_performance(report, styles)

    story.append(PageBreak())
    story += section_technical(report, styles)

    story.append(PageBreak())
    story += section_trend_charts(report, styles, doc)

    story.append(PageBreak())
    story += section_insights(report, styles)

    # Load the Azam FC logo from the report snapshot.
    logo_bytes = get_team_logo_bytes(report)


    def draw_page(canvas, doc):
        add_page_number(canvas, doc, logo_bytes)


    doc.build(
        story,
        onFirstPage=draw_page,
        onLaterPages=draw_page,
    )

    buffer.seek(0)

    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="performance_analysis_{run.id}.pdf"'
    )

    return response
